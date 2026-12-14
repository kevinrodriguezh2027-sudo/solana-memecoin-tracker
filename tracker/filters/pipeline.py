from __future__ import annotations

import logging

from ..config import FilterConfig
from ..discovery.dexscreener import DexScreener
from ..models import Candidate, Evaluation, PairInfo
from ..rpc import RpcError, SolanaRpc
from . import checks
from .gmgn import fetch_gmgn_report
from .honeypot import simulate_honeypot
from .onchain import fetch_holders, fetch_mint
from .rugcheck import fetch_report

log = logging.getLogger("filters")


class TokenEvaluator:
    """Runs the filter chain for one mint. Cheap market checks first, then RugCheck/GMGN/honeypot/RPC."""

    def __init__(self, cfg: FilterConfig, dex: DexScreener, rpc: SolanaRpc):
        self.cfg = cfg
        self.dex = dex
        self.rpc = rpc

    async def evaluate(self, cand: Candidate, pairs: list[PairInfo] | None = None, *,
                       always_check_safety: bool = False) -> Evaluation:
        """always_check_safety runs the rug checks even when the market checks fail, so an alert about a
        token someone already bought can still say whether it is safe."""
        if pairs is None:
            pairs = (await self.dex.pairs_for([cand.mint])).get(cand.mint, [])
        pair = pairs[0] if pairs else None
        ev = Evaluation(mint=cand.mint, candidate=cand, pair=pair, all_pairs=pairs, checks=[])

        ev.checks.append(checks.check_pair_exists(pair))
        if pair is None:
            return ev
        ev.checks += [
            checks.check_liquidity(pair, self.cfg),
            checks.check_age(pair, self.cfg),
            checks.check_activity(pair, self.cfg),
            *checks.check_market_structure(pair, self.cfg),
        ]
        mc_check = checks.check_market_cap(pair, self.cfg)
        if mc_check is not None:
            ev.checks.append(mc_check)

        # Only spend RugCheck, GMGN, Jupiter honeypot, and RPC calls on tokens that pass free market checks
        if any(not c.passed for c in ev.checks) and not always_check_safety:
            return ev

        if self.cfg.rugcheck.enabled:
            ev.rug = await fetch_report(self.dex.client, cand.mint)
            rug_checks = checks.check_rugcheck(ev.rug, self.cfg)
            ev.checks += rug_checks
            if any(not c.passed and not c.retryable for c in rug_checks) and not always_check_safety:
                return ev

        if self.cfg.gmgn.enabled:
            ev.gmgn = await fetch_gmgn_report(self.dex.client, cand.mint)
            for c in (
                checks.check_dev_dump(ev.gmgn, self.cfg),
                checks.check_bundlers(ev.gmgn, self.cfg),
            ):
                if c is not None:
                    ev.checks.append(c)
            if any(not c.passed and not c.retryable for c in ev.checks) and not always_check_safety:
                return ev

        ev.wash_trading_pct = checks.estimate_wash_trading_pct(pair, ev.gmgn)
        wash_check = checks.check_wash_trading(ev.wash_trading_pct, self.cfg)
        if wash_check is not None:
            ev.checks.append(wash_check)
            if not wash_check.passed and not always_check_safety:
                return ev

        if self.cfg.honeypot.enabled:
            ev.honeypot = await simulate_honeypot(
                self.dex.client,
                cand.mint,
                probe_sol=self.cfg.honeypot.probe_sol,
                slippage_bps=self.cfg.honeypot.slippage_bps,
            )
            hp_check = checks.check_honeypot(ev.honeypot, ev.gmgn, self.cfg)
            if hp_check is not None:
                ev.checks.append(hp_check)
                if not hp_check.passed and not always_check_safety:
                    return ev

        try:
            info = await fetch_mint(self.rpc, cand.mint)
            auth = checks.check_authorities(info, self.cfg)
            ev.checks += auth
            if any(not c.passed for c in auth):
                return ev
            holders = await fetch_holders(self.rpc, cand.mint)
            excl_owners = set(self.cfg.exclude_holder_owners)
            excl_accts = {p.pair_address for p in pairs}
            pct = checks.top10_pct(holders, info.supply, exclude_owners=excl_owners, exclude_accounts=excl_accts)
            ev.top10_pct = pct
            ev.checks.append(checks.check_top10(pct, self.cfg))
            max_single = checks.max_single_holder_pct(
                holders, info.supply, exclude_owners=excl_owners, exclude_accounts=excl_accts,
            )
            if ev.gmgn is not None and ev.gmgn.top_holder_pct is not None:
                max_single = max(max_single, ev.gmgn.top_holder_pct)
            ev.max_holder_pct = max_single
            ev.checks.append(checks.check_single_holder(max_single, self.cfg))
        except RpcError as e:
            ev.checks.append(checks.CheckResult("rpc", False, str(e), retryable=True))
        return ev


def log_evaluation(ev: Evaluation) -> None:
    sym = ev.pair.symbol if ev.pair else "?"
    for c in ev.checks:
        log.debug("  %s %s [%s] %s", ev.mint, "PASS" if c.passed else "FAIL", c.name, c.detail)
    if ev.passed:
        log.info("ACCEPT %s (%s) from %s/%s: %s", sym, ev.mint, ev.candidate.source, ev.candidate.detail,
                 ", ".join(f"{c.name}={c.detail}" for c in ev.checks))
    else:
        log.info("%s %s (%s) from %s/%s: %s", "DEFER " if ev.retryable else "REJECT", sym, ev.mint,
                 ev.candidate.source, ev.candidate.detail, ev.summary())
