"""Turn a raw Solana transaction (RPC getTransaction or a Helius "raw" webhook) into wallet buys."""
from __future__ import annotations

from typing import Any

from ..models import WalletBuy

WSOL = "So11111111111111111111111111111111111111112"
STABLES = {
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",  # USDC
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB",  # USDT
}
QUOTES = STABLES | {WSOL}
FEE_DUST_SOL = 0.01  # SOL moves smaller than this are fees/rent, not a purchase


def account_keys(tx: dict[str, Any]) -> list[str]:
    msg = (tx.get("transaction") or {}).get("message") or {}
    keys = [k["pubkey"] if isinstance(k, dict) else k for k in msg.get("accountKeys") or []]
    loaded = (tx.get("meta") or {}).get("loadedAddresses") or {}
    # jsonParsed already includes lookup-table keys; raw transactions list them separately
    if keys and not isinstance((msg.get("accountKeys") or [None])[0], dict):
        keys += list(loaded.get("writable") or []) + list(loaded.get("readonly") or [])
    return keys


def token_deltas(tx: dict[str, Any], owner: str) -> dict[str, float]:
    meta = tx.get("meta") or {}
    deltas: dict[str, float] = {}
    for sign, key in ((-1, "preTokenBalances"), (1, "postTokenBalances")):
        for bal in meta.get(key) or []:
            if bal.get("owner") != owner:
                continue
            ui = bal.get("uiTokenAmount") or {}
            amount = int(ui.get("amount") or 0) / 10 ** int(ui.get("decimals") or 0)
            deltas[bal["mint"]] = deltas.get(bal["mint"], 0.0) + sign * amount
    return deltas


def sol_delta(tx: dict[str, Any], wallet: str) -> float:
    meta = tx.get("meta") or {}
    keys = account_keys(tx)
    if wallet not in keys:
        return 0.0
    i = keys.index(wallet)
    pre, post = meta.get("preBalances") or [], meta.get("postBalances") or []
    if i >= len(pre) or i >= len(post):
        return 0.0
    return (post[i] - pre[i]) / 1e9


def signature_of(tx: dict[str, Any]) -> str:
    sigs = (tx.get("transaction") or {}).get("signatures") or []
    return sigs[0] if sigs else ""


def parse_buys(tx: dict[str, Any], wallet: str, label: str = "") -> list[WalletBuy]:
    """A buy is: the wallet gained a non-quote token while spending SOL or a stablecoin."""
    if not tx or (tx.get("meta") or {}).get("err") is not None:
        return []
    deltas = token_deltas(tx, wallet)
    sol_spent = -(sol_delta(tx, wallet) + deltas.get(WSOL, 0.0))
    stable_spent = -sum(deltas.get(m, 0.0) for m in STABLES)
    if sol_spent < FEE_DUST_SOL and stable_spent <= 0:
        return []
    return [
        WalletBuy(
            wallet=wallet,
            label=label,
            signature=signature_of(tx),
            mint=mint,
            token_amount=amount,
            sol_spent=sol_spent if sol_spent > 0 else 0.0,
            stable_spent=stable_spent if stable_spent > 0 else 0.0,
            block_time=tx.get("blockTime"),
        )
        for mint, amount in deltas.items()
        if mint not in QUOTES and amount > 0
    ]
