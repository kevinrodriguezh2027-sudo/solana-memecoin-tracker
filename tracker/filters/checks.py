"""Pure filter checks. Each returns a CheckResult so every decision can be logged with its reason."""
from __future__ import annotations

import time

from ..config import FilterConfig
from ..models import CheckResult, MintInfo, PairInfo
from .gmgn import GmgnReport
from .honeypot import HoneypotResult
from .rugcheck import RugReport


def check_pair_exists(pair: PairInfo | None) -> CheckResult:
    if pair is None:
        return CheckResult("pair", False, "no Solana pair on DexScreener yet", retryable=True)
    return CheckResult("pair", True, f"{pair.dex_id} {pair.pair_address}")


def check_liquidity(pair: PairInfo, cfg: FilterConfig) -> CheckResult:
    liq = pair.liquidity_usd
    if liq < cfg.min_liquidity_usd:
        return CheckResult("liquidity", False, f"${liq:,.0f} < min ${cfg.min_liquidity_usd:,.0f}", retryable=True)
    if cfg.max_liquidity_usd is not None and liq > cfg.max_liquidity_usd:
        return CheckResult("liquidity", False, f"${liq:,.0f} > max ${cfg.max_liquidity_usd:,.0f}")
    return CheckResult("liquidity", True, f"${liq:,.0f}")


def check_age(pair: PairInfo, cfg: FilterConfig, now_ms: float | None = None) -> CheckResult:
    if not pair.created_at_ms:
        return CheckResult("age", False, "pair creation time unknown", retryable=True)
    now_ms = now_ms if now_ms is not None else time.time() * 1000
    age_min = (now_ms - pair.created_at_ms) / 60_000
    if age_min < cfg.min_age_minutes:
        return CheckResult("age", False, f"{age_min:.1f}m < min {cfg.min_age_minutes:g}m", retryable=True)
    if cfg.max_age_minutes is not None and age_min > cfg.max_age_minutes:
        return CheckResult("age", False, f"{age_min:.0f}m > max {cfg.max_age_minutes:g}m")
    return CheckResult("age", True, f"{age_min:.1f}m")


def check_activity(pair: PairInfo, cfg: FilterConfig) -> CheckResult:
    txns = pair.buys_h1 + pair.sells_h1
    if pair.volume_h1 < cfg.min_volume_h1_usd:
        return CheckResult("volume", False, f"1h vol ${pair.volume_h1:,.0f} < min ${cfg.min_volume_h1_usd:,.0f}", retryable=True)
    if txns < cfg.min_txns_h1:
        return CheckResult("volume", False, f"1h txns {txns} < min {cfg.min_txns_h1}", retryable=True)
    return CheckResult("volume", True, f"1h vol ${pair.volume_h1:,.0f}, {txns} txns")


def check_authorities(info: MintInfo, cfg: FilterConfig) -> list[CheckResult]:
    out = []
    if cfg.require_mint_authority_revoked:
        if info.mint_authority:
            out.append(CheckResult("mint_authority", False, f"not revoked ({info.mint_authority})"))
        else:
            out.append(CheckResult("mint_authority", True, "revoked"))
    if cfg.require_freeze_authority_revoked:
        if info.freeze_authority:
            out.append(CheckResult("freeze_authority", False, f"not revoked ({info.freeze_authority})"))
        else:
            out.append(CheckResult("freeze_authority", True, "revoked"))
    bad = sorted(set(info.extensions) & set(cfg.reject_token2022_extensions))
    if bad:
        out.append(CheckResult("token2022", False, f"risky extension(s): {', '.join(bad)}"))
    return out


def top10_pct(
    holders: list[tuple[str, str | None, float]],
    supply: float,
    exclude_owners: set[str],
    exclude_accounts: set[str],
) -> float:
    """holders is (token account, owner, ui amount). Pool vaults and burn accounts are skipped."""
    if supply <= 0:
        return 100.0
    kept = [
        amt for acct, owner, amt in holders
        if acct not in exclude_accounts and owner not in exclude_owners and owner not in exclude_accounts
    ]
    kept.sort(reverse=True)
    return sum(kept[:10]) / supply * 100


def check_top10(pct: float, cfg: FilterConfig) -> CheckResult:
    if pct > cfg.max_top10_holders_pct:
        return CheckResult("top10_holders", False, f"{pct:.1f}% > max {cfg.max_top10_holders_pct:g}%")
    return CheckResult("top10_holders", True, f"{pct:.1f}%")


def max_single_holder_pct(
    holders: list[tuple[str, str | None, float]],
    supply: float,
    exclude_owners: set[str],
    exclude_accounts: set[str],
) -> float:
    """Largest non-pool single wallet holding % of supply (catches 25% whale stockpiling)."""
    if supply <= 0:
        return 100.0
    kept = [
        amt for acct, owner, amt in holders
        if acct not in exclude_accounts and owner not in exclude_owners and owner not in exclude_accounts
    ]
    return (max(kept) / supply * 100.0) if kept else 0.0


def check_single_holder(pct: float, cfg: FilterConfig) -> CheckResult:
    limit = cfg.max_single_holder_pct
    if limit is None:
        return CheckResult("single_holder", True, f"{pct:.1f}%")
    if pct > limit:
        return CheckResult(
            "single_holder",
            False,
            f"whale stockpiled {pct:.1f}% > max {limit:g}%",
        )
    return CheckResult("single_holder", True, f"{pct:.1f}%")


def check_market_cap(pair: PairInfo, cfg: FilterConfig) -> CheckResult | None:
    if cfg.min_market_cap_usd is None and cfg.max_market_cap_usd is None:
        return None
    mc = pair.market_cap_usd or pair.fdv_usd
    if mc is None:
        return CheckResult("market_cap", False, "unknown", retryable=True)
    if cfg.min_market_cap_usd is not None and mc < cfg.min_market_cap_usd:
        return CheckResult("market_cap", False, f"${mc:,.0f} < min ${cfg.min_market_cap_usd:,.0f}", retryable=True)
    if cfg.max_market_cap_usd is not None and mc > cfg.max_market_cap_usd:
        return CheckResult("market_cap", False, f"${mc:,.0f} > max ${cfg.max_market_cap_usd:,.0f}")
    return CheckResult("market_cap", True, f"${mc:,.0f}")


def estimate_wash_trading_pct(pair: PairInfo, gmgn: GmgnReport | None = None) -> float:
    """Estimate the percentage of volume that is wash trading (0-100%).

    Uses GMGN's direct metric when available, blended with an on-chain/DexScreener behavioral
    detector: extreme volume-to-liquidity churn + suspiciously symmetric buy/sell counts
    + huge volume with near-zero net price displacement.
    """
    heuristic = 0.0
    liq = max(pair.liquidity_usd, 1.0)
    vol_to_liq = pair.volume_h1 / liq
    txns = pair.buys_h1 + pair.sells_h1

    # 1. Turnover anomaly: organic pools rarely churn >8x liquidity per hour without huge price move
    if vol_to_liq > 4.0:
        heuristic += min(45.0, (vol_to_liq - 4.0) * 3.0)

    # 2. Buy/sell symmetry anomaly under heavy churn (wash bots ping-pong buy & sell ~50/50)
    if txns >= 40 and vol_to_liq > 3.0:
        buy_ratio = pair.buys_h1 / txns
        symmetry = 1.0 - min(1.0, abs(buy_ratio - 0.5) * 4.0)  # 1.0 at exact 50/50
        heuristic += symmetry * min(30.0, vol_to_liq * 2.5)

    # 3. High volume with tiny net price change = self-trading churn
    if pair.price_change_h1 is not None and vol_to_liq > 5.0:
        abs_move = abs(pair.price_change_h1)
        if abs_move < 15.0:
            heuristic += (15.0 - abs_move) * 1.5

    heuristic = round(min(99.0, max(0.0, heuristic)), 1)
    if gmgn is not None and gmgn.wash_trading_pct is not None:
        return round(max(gmgn.wash_trading_pct, heuristic * 0.85), 1)
    return heuristic


def check_wash_trading(wash_pct: float, cfg: FilterConfig) -> CheckResult | None:
    if cfg.max_wash_trading_pct is None:
        return None
    if wash_pct > cfg.max_wash_trading_pct:
        return CheckResult(
            "wash_trading",
            False,
            f"~{wash_pct:.0f}% wash trading > max {cfg.max_wash_trading_pct:g}%",
        )
    return CheckResult("wash_trading", True, f"~{wash_pct:.0f}%")


def check_dev_dump(gmgn: GmgnReport | None, cfg: FilterConfig) -> CheckResult | None:
    """Catch early developer dumps like 'developer sold 32% within 3 minutes'."""
    if gmgn is None:
        return None
    gc = cfg.gmgn
    if gmgn.creator_status in ("creator_close", "creator_sell_all"):
        sold = gmgn.dev_sold_pct if gmgn.dev_sold_pct is not None else 100.0
        within = f" within {gmgn.dev_sold_within_min:.0f}m" if gmgn.dev_sold_within_min is not None else ""
        return CheckResult("dev_dump", False, f"dev dumped {sold:.0f}%{within} ({gmgn.creator_status})")
    if gmgn.dev_sold_pct is not None and gmgn.dev_sold_pct > gc.max_dev_sold_pct:
        within = f" within {gmgn.dev_sold_within_min:.0f}m" if gmgn.dev_sold_within_min is not None else ""
        return CheckResult(
            "dev_dump",
            False,
            f"dev sold {gmgn.dev_sold_pct:.1f}%{within} > max {gc.max_dev_sold_pct:g}%",
        )
    if gmgn.dev_sold_pct is not None:
        return CheckResult("dev_dump", True, f"dev sold {gmgn.dev_sold_pct:.1f}%")
    return None


def check_bundlers(gmgn: GmgnReport | None, cfg: FilterConfig) -> CheckResult | None:
    if gmgn is None or gmgn.bundled_pct is None:
        return None
    if gmgn.bundled_pct > cfg.gmgn.max_bundled_pct:
        return CheckResult(
            "bundlers",
            False,
            f"bundled/sniper wallets hold {gmgn.bundled_pct:.1f}% > max {cfg.gmgn.max_bundled_pct:g}%",
        )
    return CheckResult("bundlers", True, f"{gmgn.bundled_pct:.1f}%")


def check_honeypot(
    hp: HoneypotResult | None,
    gmgn: GmgnReport | None,
    cfg: FilterConfig,
) -> CheckResult | None:
    if gmgn is not None and gmgn.is_honeypot:
        return CheckResult("honeypot", False, "flagged as honeypot by GMGN")
    if gmgn is not None and gmgn.sell_tax_pct is not None and gmgn.sell_tax_pct > cfg.honeypot.max_roundtrip_loss_pct:
        return CheckResult(
            "honeypot",
            False,
            f"sell tax {gmgn.sell_tax_pct:.1f}% > max {cfg.honeypot.max_roundtrip_loss_pct:g}%",
        )
    if hp is None:
        return None
    if hp.is_honeypot:
        return CheckResult("honeypot", False, hp.reason or "failed Jupiter sell simulation")
    if hp.roundtrip_loss_pct is not None and hp.roundtrip_loss_pct > cfg.honeypot.max_roundtrip_loss_pct:
        return CheckResult(
            "honeypot",
            False,
            f"round-trip loss {hp.roundtrip_loss_pct:.1f}% > max {cfg.honeypot.max_roundtrip_loss_pct:g}%",
        )
    loss_str = f"{hp.roundtrip_loss_pct:.1f}% round-trip" if hp.roundtrip_loss_pct is not None else "sellable"
    return CheckResult("honeypot", True, loss_str)


def check_market_structure(pair: PairInfo, cfg: FilterConfig) -> list[CheckResult]:
    out = []
    fdv = pair.fdv_usd or pair.market_cap_usd
    if cfg.min_liquidity_to_fdv is not None and fdv:
        ratio = pair.liquidity_usd / fdv
        ok = ratio >= cfg.min_liquidity_to_fdv
        detail = f"{ratio:.1%}" if ok else f"{ratio:.1%} < min {cfg.min_liquidity_to_fdv:.0%}"
        out.append(CheckResult("liquidity_to_fdv", ok, detail, retryable=not ok))
    if cfg.max_volume_to_liquidity_h1 is not None and pair.liquidity_usd > 0:
        ratio = pair.volume_h1 / pair.liquidity_usd
        ok = ratio <= cfg.max_volume_to_liquidity_h1
        detail = f"{ratio:.1f}x" if ok else f"{ratio:.1f}x > max {cfg.max_volume_to_liquidity_h1:g}x"
        out.append(CheckResult("volume_to_liquidity", ok, detail, retryable=not ok))
    return out


def check_rugcheck(report: RugReport | None, cfg: FilterConfig) -> list[CheckResult]:
    """Missing data never passes: an unknown LP lock is treated the same as an unlocked one."""
    rc = cfg.rugcheck
    if report is None:
        return [CheckResult("rugcheck", False, "no RugCheck report yet", retryable=True)]
    if report.rugged:
        return [CheckResult("rugcheck", False, "flagged as rugged")]
    out = []
    if rc.reject_danger_flags and report.dangers:
        out.append(CheckResult("danger_flags", False, ", ".join(report.dangers)))
    if report.score is None:
        out.append(CheckResult("risk_score", False, "unknown", retryable=True))
    elif report.score > rc.max_risk_score:
        out.append(CheckResult("risk_score", False, f"{report.score:g} > max {rc.max_risk_score:g}"))
    else:
        out.append(CheckResult("risk_score", True, f"{report.score:g}"))
    if report.lp_locked_pct is None:
        out.append(CheckResult("lp_locked", False, "unknown", retryable=True))
    elif report.lp_locked_pct < rc.min_lp_locked_pct:
        out.append(CheckResult("lp_locked", False, f"{report.lp_locked_pct:.0f}% < min {rc.min_lp_locked_pct:g}%"))
    else:
        out.append(CheckResult("lp_locked", True, f"{report.lp_locked_pct:.0f}%"))
    if report.creator_pct is None:
        out.append(CheckResult("dev_holdings", False, "unknown", retryable=True))
    elif report.creator_pct > rc.max_creator_pct:
        out.append(CheckResult("dev_holdings", False, f"{report.creator_pct:.1f}% > max {rc.max_creator_pct:g}%"))
    else:
        out.append(CheckResult("dev_holdings", True, f"{report.creator_pct:.1f}%"))
    if report.insider_pct > rc.max_insider_pct:
        out.append(CheckResult("insiders", False, f"{report.insider_networks} linked wallet network(s) hold "
                                                  f"{report.insider_pct:.1f}% > max {rc.max_insider_pct:g}%"))
    else:
        out.append(CheckResult("insiders", True, f"{report.insider_pct:.1f}%"))
    return out
