from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Candidate:
    """A token we want to evaluate, plus where it came from."""

    mint: str
    source: str
    detail: str = ""


@dataclass
class PairInfo:
    pair_address: str
    dex_id: str
    url: str
    symbol: str
    name: str
    quote_symbol: str
    price_usd: float | None
    liquidity_usd: float
    fdv_usd: float | None
    market_cap_usd: float | None
    volume_m5: float
    volume_h1: float
    volume_h24: float
    buys_h1: int
    sells_h1: int
    created_at_ms: int | None
    buys_m5: int = 0
    sells_m5: int = 0
    price_change_m5: float | None = None
    price_change_h1: float | None = None
    boosts_active: int = 0

    @classmethod
    def from_dexscreener(cls, p: dict[str, Any]) -> "PairInfo":
        vol = p.get("volume") or {}
        txns = p.get("txns") or {}
        h1 = txns.get("h1") or {}
        m5 = txns.get("m5") or {}
        chg = p.get("priceChange") or {}
        base = p.get("baseToken") or {}
        quote = p.get("quoteToken") or {}
        return cls(
            pair_address=p.get("pairAddress", ""),
            dex_id=p.get("dexId", ""),
            url=p.get("url", ""),
            symbol=base.get("symbol", "?"),
            name=base.get("name", "?"),
            quote_symbol=quote.get("symbol", "?"),
            price_usd=_float(p.get("priceUsd")),
            liquidity_usd=_float((p.get("liquidity") or {}).get("usd")) or 0.0,
            fdv_usd=_float(p.get("fdv")),
            market_cap_usd=_float(p.get("marketCap")),
            volume_m5=_float(vol.get("m5")) or 0.0,
            volume_h1=_float(vol.get("h1")) or 0.0,
            volume_h24=_float(vol.get("h24")) or 0.0,
            buys_h1=int(h1.get("buys") or 0),
            sells_h1=int(h1.get("sells") or 0),
            created_at_ms=p.get("pairCreatedAt"),
            buys_m5=int(m5.get("buys") or 0),
            sells_m5=int(m5.get("sells") or 0),
            price_change_m5=_float(chg.get("m5")),
            price_change_h1=_float(chg.get("h1")),
            boosts_active=int((p.get("boosts") or {}).get("active") or 0),
        )


@dataclass
class MintInfo:
    program: str
    decimals: int
    supply: float
    mint_authority: str | None
    freeze_authority: str | None
    extensions: list[str] = field(default_factory=list)


@dataclass
class CheckResult:
    name: str
    passed: bool
    detail: str
    # Soft failures (too young, liquidity still filling) can pass later, so they get re-checked
    retryable: bool = False


@dataclass
class Evaluation:
    mint: str
    candidate: Candidate
    pair: PairInfo | None
    all_pairs: list[PairInfo]
    checks: list[CheckResult]
    top10_pct: float | None = None
    max_holder_pct: float | None = None
    wash_trading_pct: float | None = None
    rug: Any = None  # filters.rugcheck.RugReport when the RugCheck lookup ran
    gmgn: Any = None  # filters.gmgn.GmgnReport when GMGN lookup ran
    honeypot: Any = None  # filters.honeypot.HoneypotResult when honeypot simulation ran
    alpha: Any = None  # trading.scoring.AlphaSignal when scored

    @property
    def passed(self) -> bool:
        return bool(self.checks) and all(c.passed for c in self.checks)

    @property
    def failures(self) -> list[CheckResult]:
        return [c for c in self.checks if not c.passed]

    @property
    def retryable(self) -> bool:
        fails = self.failures
        return bool(fails) and all(c.retryable for c in fails)

    def summary(self) -> str:
        if self.passed:
            return "passed all checks"
        return "; ".join(f"{c.name}: {c.detail}" for c in self.failures)


@dataclass
class WalletBuy:
    wallet: str
    label: str
    signature: str
    mint: str
    token_amount: float
    sol_spent: float
    stable_spent: float
    block_time: int | None


@dataclass
class SocialPost:
    id: str
    event: str
    handle: str
    text: str
    url: str
    created_at: str
    post_type: str
    raw: dict[str, Any] = field(repr=False, default_factory=dict)


def _float(v: Any) -> float | None:
    try:
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None
