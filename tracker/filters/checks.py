"""Pure filter checks. Each returns a CheckResult so every decision can be logged with its reason."""
from __future__ import annotations

import time

from ..config import FilterConfig
from ..models import CheckResult, MintInfo, PairInfo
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
