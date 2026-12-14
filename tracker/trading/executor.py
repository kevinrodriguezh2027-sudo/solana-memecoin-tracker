"""Order execution adapters: PaperExecutor (live quotes, zero real SOL risk) & JupiterLiveExecutor."""
from __future__ import annotations

import asyncio
import base64
import logging
import time
from dataclasses import dataclass

import httpx

from ..filters.honeypot import SOL_MINT, _jupiter_quote
from ..http import HttpError, request_json
from ..rpc import RpcError, SolanaRpc

log = logging.getLogger("trading.executor")

JUPITER_SWAP_URLS = (
    "https://lite-api.jup.ag/swap/v1/swap",
    "https://quote-api.jup.ag/v6/swap",
)


@dataclass
class ExecutionResult:
    ok: bool
    mode: str  # paper | live
    side: str  # BUY | SELL
    mint: str
    sol_amount: float
    token_amount: float
    price_usd: float | None
    slippage_pct: float
    tx_sig: str = ""
    error: str = ""


class PaperExecutor:
    """Simulates real fills using live Jupiter quotes (with realistic slippage/fee fallback)."""

    def __init__(self, client: httpx.AsyncClient, slippage_bps: int = 500, priority_fee_lamports: int = 100_000):
        self.client = client
        self.slippage_bps = slippage_bps
        self.priority_fee_sol = priority_fee_lamports / 1_000_000_000
        # Maps mint -> (raw_units_per_ui_token) so Jupiter raw quotes & DexScreener UI fallbacks never mix units
        self._raw_per_ui: dict[str, float] = {}

    async def buy(
        self,
        mint: str,
        sol_amount: float,
        *,
        fallback_price_usd: float | None = None,
        sol_usd: float | None = None,
    ) -> ExecutionResult:
        lamports_in = int(sol_amount * 1_000_000_000)
        q = await _jupiter_quote(self.client, SOL_MINT, mint, lamports_in, slippage_bps=self.slippage_bps)
        if q is not None:
            tokens_raw = float(q["outAmount"])
            impact = abs(float(q.get("priceImpactPct") or 0.0)) * 100.0
            eff_sol = sol_amount + self.priority_fee_sol
            if fallback_price_usd and fallback_price_usd > 0 and sol_usd and sol_usd > 0:
                ui_tokens = (sol_amount * sol_usd) / fallback_price_usd
                if ui_tokens > 0 and tokens_raw > 0:
                    self._raw_per_ui[mint] = tokens_raw / ui_tokens
                return ExecutionResult(
                    ok=True,
                    mode="paper",
                    side="BUY",
                    mint=mint,
                    sol_amount=eff_sol,
                    token_amount=ui_tokens,
                    price_usd=fallback_price_usd,
                    slippage_pct=round(impact, 2),
                    tx_sig=f"paper-buy-{int(time.time() * 1000)}",
                )
            self._raw_per_ui[mint] = 1.0
            return ExecutionResult(
                ok=True,
                mode="paper",
                side="BUY",
                mint=mint,
                sol_amount=eff_sol,
                token_amount=tokens_raw,
                price_usd=fallback_price_usd,
                slippage_pct=round(impact, 2),
                tx_sig=f"paper-buy-{int(time.time() * 1000)}",
            )

        # Fallback to live DexScreener price with conservative 1.5% simulated slippage
        if fallback_price_usd and fallback_price_usd > 0 and sol_usd and sol_usd > 0:
            sim_slip = 0.015
            fill_price = fallback_price_usd * (1.0 + sim_slip)
            tokens = (sol_amount * sol_usd) / fill_price
            self._raw_per_ui.pop(mint, None)
            return ExecutionResult(
                ok=True,
                mode="paper",
                side="BUY",
                mint=mint,
                sol_amount=sol_amount + self.priority_fee_sol,
                token_amount=tokens,
                price_usd=fill_price,
                slippage_pct=1.5,
                tx_sig=f"paper-buy-{int(time.time() * 1000)}",
            )

        return ExecutionResult(
            ok=False, mode="paper", side="BUY", mint=mint,
            sol_amount=0.0, token_amount=0.0, price_usd=fallback_price_usd,
            slippage_pct=0.0, error="no Jupiter quote or fallback USD price available",
        )

    async def sell(
        self,
        mint: str,
        token_amount: float,
        *,
        fallback_price_usd: float | None = None,
        sol_usd: float | None = None,
        emergency: bool = False,
    ) -> ExecutionResult:
        slip_bps = max(self.slippage_bps, 1500) if emergency else self.slippage_bps
        scale = self._raw_per_ui.get(mint)
        q = None
        if scale is not None and scale > 0:
            raw_int = int(token_amount * scale)
            if raw_int >= 1:
                q = await _jupiter_quote(self.client, mint, SOL_MINT, raw_int, slippage_bps=slip_bps)
        if q is not None:
            sol_out = max(0.0, int(q["outAmount"]) / 1_000_000_000 - self.priority_fee_sol)
            impact = abs(float(q.get("priceImpactPct") or 0.0)) * 100.0
            return ExecutionResult(
                ok=True,
                mode="paper",
                side="SELL",
                mint=mint,
                sol_amount=sol_out,
                token_amount=token_amount,
                price_usd=fallback_price_usd,
                slippage_pct=round(impact, 2),
                tx_sig=f"paper-sell-{int(time.time() * 1000)}",
            )

        if fallback_price_usd is not None and sol_usd and sol_usd > 0:
            sim_slip = 0.03 if emergency else 0.015
            fill_price = fallback_price_usd * (1.0 - sim_slip)
            sol_out = max(0.0, (token_amount * fill_price) / sol_usd - self.priority_fee_sol)
            return ExecutionResult(
                ok=True,
                mode="paper",
                side="SELL",
                mint=mint,
                sol_amount=sol_out,
                token_amount=token_amount,
                price_usd=fill_price,
                slippage_pct=round(sim_slip * 100, 2),
                tx_sig=f"paper-sell-{int(time.time() * 1000)}",
            )

        return ExecutionResult(
            ok=False, mode="paper", side="SELL", mint=mint,
            sol_amount=0.0, token_amount=token_amount, price_usd=fallback_price_usd,
            slippage_pct=0.0, error="no Jupiter quote or fallback price available for sell",
        )


class JupiterLiveExecutor:
    """Live Solana swap executor via Jupiter v6/v1 Swap API + local Ed25519 signing.

    Requires TRADING_WALLET_PRIVATE_KEY (base58 secret key) and `solders` installed.
    Never logs or persists the private key.
    """

    def __init__(
        self,
        client: httpx.AsyncClient,
        rpc: SolanaRpc,
        private_key_b58: str,
        slippage_bps: int = 500,
        priority_fee_lamports: int = 100_000,
    ):
        self.client = client
        self.rpc = rpc
        self._private_key_b58 = private_key_b58
        self.slippage_bps = slippage_bps
        self.priority_fee_lamports = priority_fee_lamports

    def _load_keypair(self):
        if not self._private_key_b58:
            raise RuntimeError("TRADING_WALLET_PRIVATE_KEY is not set in .env")
        try:
            from solders.keypair import Keypair  # type: ignore
        except ImportError as e:
            raise RuntimeError("live trading requires `pip install solders`") from e
        return Keypair.from_base58_string(self._private_key_b58)

    async def _execute_swap(self, quote: dict, side: str, mint: str, sol_amount: float, token_amount: float,
                            price_usd: float | None, emergency: bool) -> ExecutionResult:
        try:
            kp = self._load_keypair()
            from solders.transaction import VersionedTransaction  # type: ignore
        except Exception as e:
            return ExecutionResult(False, "live", side, mint, 0.0, 0.0, price_usd, 0.0, error=str(e))

        body = {
            "quoteResponse": quote,
            "userPublicKey": str(kp.pubkey()),
            "wrapAndUnwrapSol": True,
            "dynamicComputeUnitLimit": True,
            "prioritizationFeeLamports": self.priority_fee_lamports * (3 if emergency else 1),
        }
        swap_resp = None
        for url in JUPITER_SWAP_URLS:
            try:
                swap_resp = await request_json(self.client, "POST", url, json=body, retries=1, timeout=12)
                if isinstance(swap_resp, dict) and swap_resp.get("swapTransaction"):
                    break
            except HttpError as e:
                log.warning("Jupiter swap build %s failed: %s", url, e)

        if not swap_resp or not swap_resp.get("swapTransaction"):
            return ExecutionResult(False, "live", side, mint, 0.0, 0.0, price_usd, 0.0,
                                   error="Jupiter failed to build swapTransaction")

        try:
            raw_tx = base64.b64decode(swap_resp["swapTransaction"])
            tx = VersionedTransaction.from_bytes(raw_tx)
            signed = VersionedTransaction(tx.message, [kp])
            signed_b64 = base64.b64encode(bytes(signed)).decode("ascii")
            sig = await self.rpc.call(
                "sendTransaction",
                [signed_b64, {"encoding": "base64", "skipPreflight": True, "maxRetries": 3}],
            )
            confirmed, err_msg = await self._confirm_signature(str(sig))
            if not confirmed:
                return ExecutionResult(
                    False, "live", side, mint, 0.0, 0.0, price_usd, 0.0,
                    tx_sig=str(sig), error=err_msg or "swap transaction did not confirm on-chain",
                )
        except (RpcError, Exception) as e:
            return ExecutionResult(False, "live", side, mint, 0.0, 0.0, price_usd, 0.0, error=str(e))

        impact = abs(float(quote.get("priceImpactPct") or 0.0)) * 100.0
        return ExecutionResult(
            ok=True,
            mode="live",
            side=side,
            mint=mint,
            sol_amount=sol_amount,
            token_amount=token_amount,
            price_usd=price_usd,
            slippage_pct=round(impact, 2),
            tx_sig=str(sig),
        )

    async def _confirm_signature(self, sig: str, timeout_sec: float = 20.0) -> tuple[bool, str]:
        """Poll getSignatureStatuses until confirmed/finalized or on-chain error/timeout."""
        deadline = time.monotonic() + timeout_sec
        while time.monotonic() < deadline:
            try:
                res = await self.rpc.call("getSignatureStatuses", [[sig], {"searchTransactionHistory": True}])
                val = (res.get("value") or [None])[0] if isinstance(res, dict) else None
                if isinstance(val, dict):
                    if val.get("err") is not None:
                        return False, f"on-chain tx error: {val['err']}"
                    if val.get("confirmationStatus") in ("confirmed", "finalized"):
                        return True, ""
            except RpcError as e:
                log.debug("getSignatureStatuses poll failed for %s: %s", sig, e)
            await asyncio.sleep(1.0)
        return False, f"tx {sig} not confirmed within {timeout_sec:.0f}s"

    async def buy(
        self,
        mint: str,
        sol_amount: float,
        *,
        fallback_price_usd: float | None = None,
        sol_usd: float | None = None,
    ) -> ExecutionResult:
        lamports_in = int(sol_amount * 1_000_000_000)
        q = await _jupiter_quote(self.client, SOL_MINT, mint, lamports_in, slippage_bps=self.slippage_bps)
        if q is None:
            return ExecutionResult(False, "live", "BUY", mint, 0.0, 0.0, fallback_price_usd, 0.0,
                                   error="no Jupiter buy quote")
        return await self._execute_swap(q, "BUY", mint, sol_amount, float(q["outAmount"]),
                                        fallback_price_usd, emergency=False)

    async def sell(
        self,
        mint: str,
        token_amount: float,
        *,
        fallback_price_usd: float | None = None,
        sol_usd: float | None = None,
        emergency: bool = False,
    ) -> ExecutionResult:
        slip_bps = max(self.slippage_bps, 2000) if emergency else self.slippage_bps
        q = await _jupiter_quote(self.client, mint, SOL_MINT, int(token_amount), slippage_bps=slip_bps)
        if q is None:
            return ExecutionResult(False, "live", "SELL", mint, 0.0, token_amount, fallback_price_usd, 0.0,
                                   error="no Jupiter sell quote")
        sol_out = int(q["outAmount"]) / 1_000_000_000
        return await self._execute_swap(q, "SELL", mint, sol_out, token_amount, fallback_price_usd, emergency=emergency)
