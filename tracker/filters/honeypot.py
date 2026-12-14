"""Live Jupiter round-trip honeypot simulator.

Quotes SOL -> TOKEN and immediately quotes TOKEN -> SOL for the exact received amount.
If there is no sell route, or the round-trip loss (sell tax / hidden fee / illiquid trap)
exceeds the configured threshold, the token fails the honeypot test.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

import httpx

from ..http import HttpError, request_json

log = logging.getLogger("filters.honeypot")

SOL_MINT = "So11111111111111111111111111111111111111112"
JUPITER_QUOTE_URLS = (
    "https://lite-api.jup.ag/swap/v1/quote",
    "https://quote-api.jup.ag/v6/quote",
)


@dataclass
class HoneypotResult:
    can_buy: bool
    can_sell: bool
    roundtrip_loss_pct: float | None
    buy_impact_pct: float | None
    sell_impact_pct: float | None
    reason: str = ""

    @property
    def is_honeypot(self) -> bool:
        return not self.can_buy or not self.can_sell


async def _jupiter_quote(
    client: httpx.AsyncClient,
    input_mint: str,
    output_mint: str,
    amount: int,
    slippage_bps: int = 500,
) -> dict | None:
    params = {
        "inputMint": input_mint,
        "outputMint": output_mint,
        "amount": str(amount),
        "slippageBps": str(slippage_bps),
    }
    for url in JUPITER_QUOTE_URLS:
        try:
            data = await request_json(client, "GET", url, params=params, retries=1, timeout=8)
            if isinstance(data, dict) and data.get("outAmount"):
                return data
        except HttpError as e:
            log.debug("Jupiter quote %s failed: %s", url, e)
            continue
    return None


async def simulate_honeypot(
    client: httpx.AsyncClient,
    mint: str,
    probe_sol: float = 0.1,
    slippage_bps: int = 500,
) -> HoneypotResult | None:
    """Simulate a real buy + immediate sell on Jupiter. Returns None only if Jupiter itself is unreachable."""
    lamports_in = max(1_000_000, int(probe_sol * 1_000_000_000))
    buy_q = await _jupiter_quote(client, SOL_MINT, mint, lamports_in, slippage_bps=slippage_bps)
    if buy_q is None:
        return HoneypotResult(
            can_buy=False,
            can_sell=False,
            roundtrip_loss_pct=100.0,
            buy_impact_pct=None,
            sell_impact_pct=None,
            reason="no buy route on Jupiter",
        )

    tokens_out = int(buy_q["outAmount"])
    buy_impact = _impact_pct(buy_q.get("priceImpactPct"))
    if tokens_out <= 0:
        return HoneypotResult(
            can_buy=False,
            can_sell=False,
            roundtrip_loss_pct=100.0,
            buy_impact_pct=buy_impact,
            sell_impact_pct=None,
            reason="zero output tokens on buy quote",
        )

    sell_q = await _jupiter_quote(client, mint, SOL_MINT, tokens_out, slippage_bps=slippage_bps)
    if sell_q is None:
        return HoneypotResult(
            can_buy=True,
            can_sell=False,
            roundtrip_loss_pct=100.0,
            buy_impact_pct=buy_impact,
            sell_impact_pct=None,
            reason="unsellable — no Jupiter sell route (honeypot)",
        )

    lamports_back = int(sell_q["outAmount"])
    sell_impact = _impact_pct(sell_q.get("priceImpactPct"))
    if lamports_back <= 0:
        return HoneypotResult(
            can_buy=True,
            can_sell=False,
            roundtrip_loss_pct=100.0,
            buy_impact_pct=buy_impact,
            sell_impact_pct=sell_impact,
            reason="zero SOL returned on sell quote (honeypot)",
        )

    loss_pct = max(0.0, (1.0 - lamports_back / lamports_in) * 100.0)
    return HoneypotResult(
        can_buy=True,
        can_sell=True,
        roundtrip_loss_pct=round(loss_pct, 2),
        buy_impact_pct=buy_impact,
        sell_impact_pct=sell_impact,
        reason=f"round-trip loss {loss_pct:.1f}%",
    )


def _impact_pct(v: object) -> float | None:
    try:
        return abs(float(v)) * 100.0 if v is not None else None
    except (TypeError, ValueError):
        return None
