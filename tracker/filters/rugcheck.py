"""RugCheck report lookup. Free public API, no key needed."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import httpx

from ..http import HttpError, request_json

REPORT_URL = "https://api.rugcheck.xyz/v1/tokens/{}/report"


@dataclass
class RugReport:
    score: float | None  # RugCheck normalised risk score, 0 (clean) to 100
    rugged: bool
    lp_locked_pct: float | None  # burned or locked share of LP in the deepest market
    creator_pct: float | None  # share of supply still held by the deployer
    insider_pct: float  # share of supply held by linked wallet networks
    insider_networks: int
    dangers: list[str] = field(default_factory=list)

    @classmethod
    def from_api(cls, d: dict[str, Any]) -> "RugReport":
        supply = float((d.get("token") or {}).get("supply") or 0)

        def pct(raw: Any) -> float | None:
            return float(raw) / supply * 100 if supply > 0 and raw is not None else None

        lp_locked = None
        deepest = -1.0
        for m in d.get("markets") or []:
            lp = m.get("lp") or {}
            if lp.get("lpLockedPct") is None:
                continue
            size = float(lp.get("quoteUSD") or 0) + float(lp.get("baseUSD") or 0)
            if size > deepest:
                deepest, lp_locked = size, float(lp["lpLockedPct"])
        nets = d.get("insiderNetworks") or []
        score = d.get("score_normalised")
        return cls(
            score=float(score) if score is not None else None,
            rugged=bool(d.get("rugged")),
            lp_locked_pct=lp_locked,
            creator_pct=pct(d.get("creatorBalance")),
            insider_pct=pct(sum(float(n.get("currentHolding") or 0) for n in nets)) or 0.0,
            insider_networks=len(nets),
            dangers=[str(r.get("name")) for r in d.get("risks") or [] if r.get("level") == "danger"],
        )


async def fetch_report(client: httpx.AsyncClient, mint: str) -> RugReport | None:
    """None when RugCheck has no usable report for the mint (too new, or the API is down)."""
    try:
        data = await request_json(client, "GET", REPORT_URL.format(mint), retries=2)
    except HttpError:
        return None
    if not isinstance(data, dict) or not data.get("token"):
        return None
    return RugReport.from_api(data)
