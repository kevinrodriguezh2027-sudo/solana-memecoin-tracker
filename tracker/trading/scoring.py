"""Multi-factor alpha, narrative, and dynamic position-sizing algorithm.

Separates genuine high-asymmetry runners (HOLD) from fast momentum plays (SCALP) and noise (SKIP)
by combining five orthogonal pillars:
1. Safety & holder distribution (0-25)
2. Early market-cap asymmetry (0-20)
3. Organic momentum & 5m buyer acceleration (0-25)
4. Smart-money & tracked whale confluence (0-15)
5. Narrative & social backing (0-15)
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..config import TradingConfig
from ..models import Evaluation


@dataclass
class AlphaSignal:
    total_score: float  # 0..100
    strategy: str  # "SKIP" | "SCALP" | "HOLD"
    position_sol: float
    safety_score: float
    mcap_score: float
    momentum_score: float
    smart_money_score: float
    narrative_score: float
    reasons: list[str] = field(default_factory=list)


def score_alpha(
    ev: Evaluation,
    cfg: TradingConfig,
    *,
    whale_buys: int = 0,
    kol_mentions: int = 0,
) -> AlphaSignal:
    p = ev.pair
    if p is None or not ev.passed:
        return AlphaSignal(
            total_score=0.0,
            strategy="SKIP",
            position_sol=0.0,
            safety_score=0.0,
            mcap_score=0.0,
            momentum_score=0.0,
            smart_money_score=0.0,
            narrative_score=0.0,
            reasons=["failed anti-rug / safety gate"],
        )

    reasons: list[str] = []

    # ---- 1. Safety & Distribution (0..25) ----
    safety = 10.0  # baseline for passing every hard rug check
    if ev.top10_pct is not None:
        if ev.top10_pct <= 15.0:
            safety += 5.0
            reasons.append(f"clean top10 {ev.top10_pct:.1f}%")
        elif ev.top10_pct <= 22.0:
            safety += 3.0
    if ev.max_holder_pct is not None and ev.max_holder_pct <= 4.0:
        safety += 3.0
    if ev.wash_trading_pct is not None:
        if ev.wash_trading_pct <= 15.0:
            safety += 4.0
            reasons.append(f"organic volume (~{ev.wash_trading_pct:.0f}% wash)")
        elif ev.wash_trading_pct <= 25.0:
            safety += 2.0
    if ev.honeypot is not None and ev.honeypot.roundtrip_loss_pct is not None:
        if ev.honeypot.roundtrip_loss_pct <= 3.0:
            safety += 3.0
        elif ev.honeypot.roundtrip_loss_pct <= 6.0:
            safety += 1.5
    safety = min(25.0, safety)

    # ---- 2. Early Market-Cap Asymmetry (0..20) ----
    mc = p.market_cap_usd or p.fdv_usd or 0.0
    mcap_score = 0.0
    if 20_000 <= mc <= 250_000:
        mcap_score = 16.0
        reasons.append(f"early MC ${mc / 1_000:.0f}k")
    elif 250_000 < mc <= 750_000:
        mcap_score = 12.0
        reasons.append(f"mid-early MC ${mc / 1_000:.0f}k")
    elif 750_000 < mc <= 2_500_000:
        mcap_score = 8.0
    elif mc > 0:
        mcap_score = 4.0
    if mc > 0 and (p.liquidity_usd / mc) >= 0.12:
        mcap_score = min(20.0, mcap_score + 4.0)

    # ---- 3. Organic Momentum & 5m Acceleration (0..25) ----
    momentum = 0.0
    txns_h1 = p.buys_h1 + p.sells_h1
    txns_m5 = p.buys_m5 + p.sells_m5

    buy_ratio_h1 = (p.buys_h1 / txns_h1) if txns_h1 > 0 else 0.5
    buy_ratio_m5 = (p.buys_m5 / txns_m5) if txns_m5 >= 5 else buy_ratio_h1

    if buy_ratio_m5 >= 0.62:
        momentum += 10.0
        reasons.append(f"strong buy pressure {buy_ratio_m5:.0%}")
    elif buy_ratio_m5 >= 0.54:
        momentum += 6.0
    elif buy_ratio_m5 >= 0.48:
        momentum += 2.0

    # 5m volume acceleration vs 1h run-rate
    if p.volume_h1 > 0 and p.volume_m5 > 0:
        accel = (p.volume_m5 * 12.0) / p.volume_h1
        if accel >= 1.8:
            momentum += 9.0
            reasons.append(f"5m vol accelerating {accel:.1f}x")
        elif accel >= 1.2:
            momentum += 5.0
        elif accel >= 0.8:
            momentum += 2.0
    elif p.volume_h1 >= 25_000:
        momentum += 4.0

    # Healthy positive impulse (not already vertical +300% blowoff top)
    if p.price_change_m5 is not None:
        if 3.0 <= p.price_change_m5 <= 45.0:
            momentum += 6.0
        elif 0.0 < p.price_change_m5 < 3.0:
            momentum += 3.0
        elif p.price_change_m5 > 80.0:
            momentum -= 4.0  # chasing vertical candle penalty
    momentum = max(0.0, min(25.0, momentum))

    # ---- 4. Smart-Money & Whale Confluence (0..15) ----
    sm = 0.0
    gmgn_sm = ev.gmgn.smart_money_buys if ev.gmgn is not None else 0
    if gmgn_sm >= 5:
        sm += 10.0
        reasons.append(f"{gmgn_sm} GMGN smart-money buys")
    elif gmgn_sm >= 2:
        sm += 6.0
        reasons.append(f"{gmgn_sm} GMGN smart-money buys")
    elif gmgn_sm == 1:
        sm += 3.0
    if whale_buys >= 2:
        sm += 8.0
        reasons.append(f"{whale_buys} tracked whale buys")
    elif whale_buys == 1:
        sm += 5.0
        reasons.append("tracked whale buy")
    sm = min(15.0, sm)

    # ---- 5. Narrative & Social Backing (0..15) ----
    narrative = 0.0
    if kol_mentions >= 2:
        narrative += 9.0
        reasons.append(f"{kol_mentions} KOL mentions")
    elif kol_mentions == 1:
        narrative += 6.0
        reasons.append("KOL mention")
    if p.boosts_active > 0:
        narrative += 3.0
    if ev.gmgn is not None and ev.gmgn.cto_flag:
        narrative += 4.0
        reasons.append("CTO narrative")
    if ev.gmgn is not None and ev.gmgn.holder_count and ev.gmgn.holder_count >= 500:
        narrative += 3.0
    narrative = min(15.0, narrative)

    total = round(safety + mcap_score + momentum + sm + narrative, 1)

    if total < cfg.min_alpha_score:
        return AlphaSignal(
            total_score=total,
            strategy="SKIP",
            position_sol=0.0,
            safety_score=safety,
            mcap_score=mcap_score,
            momentum_score=momentum,
            smart_money_score=sm,
            narrative_score=narrative,
            reasons=reasons or [f"score {total:.1f} < min {cfg.min_alpha_score:g}"],
        )

    # Classify HOLD vs SCALP:
    # Strong narrative + smart-money/KOL backing earns the wider HOLD runner profile;
    # pure early momentum plays get the tight SCALP profile.
    has_backing = (sm + narrative) >= 10.0
    strategy = "HOLD" if (total >= cfg.hold_narrative_threshold and has_backing) else "SCALP"

    # Dynamic position sizing: scale smoothly from base_position_sol -> max_position_sol
    span = max(1.0, 95.0 - cfg.min_alpha_score)
    conviction = min(1.0, max(0.0, (total - cfg.min_alpha_score) / span))
    size_sol = round(cfg.base_position_sol + conviction * (cfg.max_position_sol - cfg.base_position_sol), 4)

    return AlphaSignal(
        total_score=total,
        strategy=strategy,
        position_sol=size_sol,
        safety_score=round(safety, 1),
        mcap_score=round(mcap_score, 1),
        momentum_score=round(momentum, 1),
        smart_money_score=round(sm, 1),
        narrative_score=round(narrative, 1),
        reasons=reasons,
    )
