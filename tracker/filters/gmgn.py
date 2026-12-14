"""GMGN token intelligence & smart-money discovery client for Solana."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

import httpx

from ..http import HttpError, request_json

log = logging.getLogger("filters.gmgn")

TOKEN_URL = "https://gmgn.ai/defi/quotation/v1/tokens/sol/{}"
RANK_URL = "https://gmgn.ai/defi/quotation/v1/rank/sol/swaps/{timeframe}"

GMGN_HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Referer": "https://gmgn.ai/",
    "Origin": "https://gmgn.ai",
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
}


@dataclass
class GmgnReport:
    mint: str
    is_honeypot: bool = False
    creator_status: str = ""
    dev_sold_pct: float | None = None
    dev_sold_within_min: float | None = None
    top_holder_pct: float | None = None
    top10_holder_pct: float | None = None
    bundled_pct: float | None = None
    wash_trading_pct: float | None = None
    smart_money_buys: int = 0
    holder_count: int | None = None
    buy_tax_pct: float | None = None
    sell_tax_pct: float | None = None
    renounced_mint: bool | None = None
    renounced_freeze: bool | None = None
    cto_flag: bool = False
    raw: dict[str, Any] = field(repr=False, default_factory=dict)


def _f(v: Any) -> float | None:
    try:
        return float(v) if v is not None and v != "" else None
    except (TypeError, ValueError):
        return None


def _pct(v: Any) -> float | None:
    """Normalize a ratio (0..1) or percentage (0..100) into 0..100."""
    val = _f(v)
    if val is None:
        return None
    return val * 100.0 if 0.0 < val <= 1.0 else val


def parse_gmgn_report(mint: str, payload: dict[str, Any]) -> GmgnReport | None:
    if not isinstance(payload, dict):
        return None
    data = payload.get("data") if isinstance(payload.get("data"), dict) else payload
    token = data.get("token") if isinstance(data.get("token"), dict) else data
    if not isinstance(token, dict) or not token:
        return None

    dev = token.get("dev") if isinstance(token.get("dev"), dict) else {}
    sec = token.get("security") if isinstance(token.get("security"), dict) else {}

    creator_status = str(
        token.get("creator_token_status")
        or dev.get("creator_token_status")
        or token.get("dev_status")
        or ""
    ).lower()

    dev_sold_pct = _pct(
        token.get("dev_sold_pct")
        if token.get("dev_sold_pct") is not None
        else dev.get("sold_pct")
    )
    if dev_sold_pct is None and creator_status in ("creator_close", "creator_sell_all"):
        dev_sold_pct = 100.0

    dev_sold_within_min = _f(
        token.get("dev_sold_within_min")
        if token.get("dev_sold_within_min") is not None
        else dev.get("sold_within_min")
    )

    is_honeypot = bool(
        token.get("is_honeypot")
        or sec.get("is_honeypot")
        or token.get("honeypot")
        or sec.get("honeypot")
    )

    renounced_mint = _bool_opt(token.get("renounced_mint", sec.get("renounced_mint")))
    renounced_freeze = _bool_opt(token.get("renounced_freeze_account", sec.get("renounced_freeze_account")))

    bundled_pct = _pct(
        token.get("rat_trader_amount_rate")
        if token.get("rat_trader_amount_rate") is not None
        else token.get("bundler_pct", token.get("sniper_pct"))
    )

    top_holder_pct = _pct(token.get("top_holder_rate") or token.get("max_holder_pct"))
    top10_holder_pct = _pct(token.get("top_10_holder_rate") or token.get("top10_holder_pct"))
    wash_trading_pct = _pct(token.get("wash_trading_pct") or token.get("wash_volume_rate"))

    smart_buys = int(
        token.get("smart_degen_count")
        or token.get("smart_buy_24h")
        or token.get("smart_money_buys")
        or 0
    )
    holders = token.get("holder_count") or token.get("holders")

    return GmgnReport(
        mint=mint,
        is_honeypot=is_honeypot,
        creator_status=creator_status,
        dev_sold_pct=dev_sold_pct,
        dev_sold_within_min=dev_sold_within_min,
        top_holder_pct=top_holder_pct,
        top10_holder_pct=top10_holder_pct,
        bundled_pct=bundled_pct,
        wash_trading_pct=wash_trading_pct,
        smart_money_buys=smart_buys,
        holder_count=int(holders) if holders is not None else None,
        buy_tax_pct=_pct(token.get("buy_tax", sec.get("buy_tax"))),
        sell_tax_pct=_pct(token.get("sell_tax", sec.get("sell_tax"))),
        renounced_mint=renounced_mint,
        renounced_freeze=renounced_freeze,
        cto_flag=bool(token.get("cto_flag")),
        raw=token,
    )


def _bool_opt(v: Any) -> bool | None:
    if v is None:
        return None
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return bool(v)
    if isinstance(v, str):
        return v.lower() in ("1", "true", "yes")
    return None


async def fetch_gmgn_report(client: httpx.AsyncClient, mint: str) -> GmgnReport | None:
    """Fetch token safety & smart-money metrics from GMGN. Returns None if unavailable/blocked."""
    try:
        data = await request_json(
            client,
            "GET",
            TOKEN_URL.format(mint),
            headers=GMGN_HEADERS,
            retries=1,
            timeout=8,
        )
    except HttpError as e:
        log.debug("GMGN lookup unavailable for %s: %s", mint, e)
        return None
    if not isinstance(data, dict):
        return None
    return parse_gmgn_report(mint, data)


async def fetch_gmgn_trending(
    client: httpx.AsyncClient,
    timeframe: str = "5m",
    limit: int = 30,
) -> list[tuple[str, str]]:
    """Return [(mint, detail)] from GMGN smart-money / trending swap rankings."""
    try:
        data = await request_json(
            client,
            "GET",
            RANK_URL.format(timeframe=timeframe),
            params={"orderby": "smart_degen_count", "direction": "desc", "filters[]": "not_honeypot"},
            headers=GMGN_HEADERS,
            retries=1,
            timeout=10,
        )
    except HttpError as e:
        log.debug("GMGN trending feed unavailable: %s", e)
        return []
    rows = ((data.get("data") or {}).get("rank") or []) if isinstance(data, dict) else []
    out: list[tuple[str, str]] = []
    for row in rows[:limit]:
        if not isinstance(row, dict):
            continue
        mint = row.get("address") or row.get("mint")
        if isinstance(mint, str) and mint:
            sm = int(row.get("smart_degen_count") or 0)
            out.append((mint, f"gmgn:{timeframe}:sm={sm}"))
    return out
