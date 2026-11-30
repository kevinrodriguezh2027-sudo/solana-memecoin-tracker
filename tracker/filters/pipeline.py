from __future__ import annotations

import logging

from ..config import FilterConfig
from ..discovery.dexscreener import DexScreener
from ..models import Candidate, Evaluation, PairInfo
from ..rpc import RpcError, SolanaRpc
from . import checks
from .onchain import fetch_holders, fetch_mint
from .rugcheck import fetch_report

log = logging.getLogger("filters")


class TokenEvaluator:
    """Runs the filter chain for one mint. Cheap market checks first, then on-chain RPC checks."""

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
        # Only spend RugCheck and RPC calls on tokens that already pass the free market checks
        if any(not c.passed for c in ev.checks) and not always_check_safety:
            return ev

        if self.cfg.rugcheck.enabled:
            ev.rug = await fetch_report(self.dex.client, cand.mint)
            rug_checks = checks.check_rugcheck(ev.rug, self.cfg)
            ev.checks += rug_checks
            if any(not c.passed and not c.retryable for c in rug_checks):
                return ev

        try:
            info = await fetch_mint(self.rpc, cand.mint)
            auth = checks.check_authorities(info, self.cfg)
            ev.checks += auth
            if any(not c.passed for c in auth):
                return ev
            holders = await fetch_holders(self.rpc, cand.mint)
            pct = checks.top10_pct(
                holders,
                info.supply,
                exclude_owners=set(self.cfg.exclude_holder_owners),
                exclude_accounts={p.pair_address for p in pairs},
            )
            ev.top10_pct = pct
            ev.checks.append(checks.check_top10(pct, self.cfg))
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
