"""Dual-mode Scalp/Hold trading engine with mid-trade rug defense & instant KOL-delete liquidation."""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import asdict, dataclass
from typing import Awaitable, Callable

from ..config import StrategyProfileConfig, TradingConfig
from ..discovery.dexscreener import DexScreener
from ..models import Evaluation, PairInfo, SocialPost, WalletBuy
from ..social.kol_watchdog import KolWatchdog, extract_tweet_id
from ..state import State
from .executor import ExecutionResult, JupiterLiveExecutor, PaperExecutor
from .scoring import AlphaSignal, score_alpha

log = logging.getLogger("trading.engine")

OnAlert = Callable[[str], Awaitable[None]]
GetSolUsd = Callable[[], Awaitable[float | None]]


@dataclass
class Position:
    mint: str
    symbol: str
    strategy: str  # SCALP | HOLD
    mode: str  # paper | live
    status: str  # open | closed
    alpha_score: float
    entry_sol: float
    remaining_cost_sol: float
    realized_sol: float
    token_amount: float
    initial_token_amount: float
    entry_price_usd: float
    current_price_usd: float
    peak_price_usd: float
    entry_liquidity_usd: float
    tp1_hit: bool = False
    tp2_hit: bool = False
    opened_at: float = 0.0
    closed_at: float | None = None
    close_reason: str | None = None
    kol_handle: str | None = None
    kol_tweet_id: str | None = None
    kol_url: str | None = None

    @property
    def unrealized_pnl_pct(self) -> float:
        if self.entry_price_usd <= 0:
            return 0.0
        return (self.current_price_usd / self.entry_price_usd - 1.0) * 100.0

    @property
    def unrealized_value_sol(self) -> float:
        if self.entry_price_usd <= 0 or self.status != "open":
            return 0.0
        return self.remaining_cost_sol * (self.current_price_usd / self.entry_price_usd)

    @property
    def total_pnl_sol(self) -> float:
        return (self.realized_sol + self.unrealized_value_sol) - self.entry_sol

    @property
    def total_pnl_pct(self) -> float:
        if self.entry_sol <= 0:
            return 0.0
        return (self.total_pnl_sol / self.entry_sol) * 100.0

    def to_db_row(self) -> dict:
        d = asdict(self)
        d["tp1_hit"] = int(self.tp1_hit)
        d["tp2_hit"] = int(self.tp2_hit)
        return d

    @classmethod
    def from_db_row(cls, row: dict) -> "Position":
        r = dict(row)
        r["tp1_hit"] = bool(r.get("tp1_hit"))
        r["tp2_hit"] = bool(r.get("tp2_hit"))
        return cls(**r)


@dataclass
class TradeRecord:
    mint: str
    symbol: str
    side: str  # BUY | SELL
    mode: str
    strategy: str
    sol_amount: float
    token_amount: float
    price_usd: float | None
    pnl_sol: float | None
    pnl_pct: float | None
    reason: str
    tx_sig: str
    ts: float


class TradingEngine:
    def __init__(
        self,
        cfg: TradingConfig,
        dex: DexScreener,
        state: State,
        executor: PaperExecutor | JupiterLiveExecutor,
        kol_watchdog: KolWatchdog,
        on_alert: OnAlert,
        get_sol_usd: GetSolUsd,
    ):
        self.cfg = cfg
        self.dex = dex
        self.state = state
        self.executor = executor
        self.kol_watchdog = kol_watchdog
        self.on_alert = on_alert
        self.get_sol_usd = get_sol_usd
        self.kill_switch = False
        self._positions: dict[str, Position] = {}
        self._mint_locks: dict[str, asyncio.Lock] = {}
        self._whale_hits: dict[str, set[str]] = {}
        self._kol_hits: dict[str, set[str]] = {}
        self._load_open_positions()

    def _mint_lock(self, mint: str) -> asyncio.Lock:
        lock = self._mint_locks.get(mint)
        if lock is None:
            lock = asyncio.Lock()
            self._mint_locks[mint] = lock
        return lock

    def _load_open_positions(self) -> None:
        for row in self.state.load_positions(status="open"):
            pos = Position.from_db_row(row)
            if pos.mode != self.cfg.mode:
                log.warning(
                    "Skipping open %s position %s (%s) while running in %s mode",
                    pos.mode, pos.symbol, pos.mint, self.cfg.mode,
                )
                continue
            self._positions[pos.mint] = pos
            if pos.kol_tweet_id and pos.kol_handle:
                self.kol_watchdog.watch(pos.mint, pos.kol_tweet_id, pos.kol_handle, pos.kol_url or "")

    def open_positions(self) -> list[Position]:
        return [p for p in self._positions.values() if p.status == "open"]

    def profile_for(self, strategy: str) -> StrategyProfileConfig:
        return self.cfg.hold if strategy == "HOLD" else self.cfg.scalp

    def record_whale_buy(self, buy: WalletBuy) -> int:
        s = self._whale_hits.setdefault(buy.mint, set())
        s.add(buy.wallet)
        return len(s)

    def record_kol_post(self, mint: str, post: SocialPost) -> int:
        s = self._kol_hits.setdefault(mint, set())
        s.add(post.handle.lower() or post.id)
        # If we ALREADY hold this coin and a KOL promotes it, arm the delete watchdog immediately!
        pos = self._positions.get(mint)
        tid = extract_tweet_id(post)
        if pos and pos.status == "open" and tid:
            self.kol_watchdog.watch(mint, tid, post.handle, post.url)
            if not pos.kol_tweet_id:
                pos.kol_handle = post.handle.lstrip("@")
                pos.kol_tweet_id = tid
                pos.kol_url = post.url
                self.state.upsert_position(pos.to_db_row())
        return len(s)

    def daily_realized_pnl_sol(self, now: float | None = None) -> float:
        cutoff = (now or time.time()) - 86_400
        trades = self.state.list_trades(limit=500)
        return sum(float(t["pnl_sol"] or 0.0) for t in trades if t["side"] == "SELL" and t["ts"] >= cutoff)

    def _available_bankroll_sol(self) -> float:
        all_pos = [Position.from_db_row(r) for r in self.state.load_positions() if r.get("mode") == self.cfg.mode]
        net_cash_flow = sum(p.realized_sol - p.entry_sol for p in all_pos)
        return max(0.0, self.cfg.starting_bankroll_sol + net_cash_flow)

    async def consider_entry(
        self,
        ev: Evaluation,
        *,
        kol_post: SocialPost | None = None,
        wallet_buy: WalletBuy | None = None,
    ) -> Position | None:
        async with self._mint_lock(ev.mint):
            return await self._consider_entry_locked(ev, kol_post=kol_post, wallet_buy=wallet_buy)

    async def _consider_entry_locked(
        self,
        ev: Evaluation,
        *,
        kol_post: SocialPost | None = None,
        wallet_buy: WalletBuy | None = None,
    ) -> Position | None:
        if not self.cfg.enabled or self.kill_switch:
            return None
        if not ev.passed or ev.pair is None:
            return None
        if ev.mint in self._positions and self._positions[ev.mint].status == "open":
            return None
        if len(self.open_positions()) >= self.cfg.max_open_positions:
            log.info("SKIP %s: max_open_positions (%d) reached", ev.pair.symbol, self.cfg.max_open_positions)
            return None

        daily_pnl = self.daily_realized_pnl_sol()
        if daily_pnl <= -abs(self.cfg.daily_loss_limit_sol):
            self.kill_switch = True
            log.warning("🛑 Daily loss limit hit (%.3f SOL <= -%.3f SOL) — kill switch engaged",
                        daily_pnl, self.cfg.daily_loss_limit_sol)
            await self.on_alert(
                f"🛑 <b>DAILY LOSS LIMIT HIT</b> ({daily_pnl:+.3f} SOL). Trading paused automatically."
            )
            return None

        whale_count = len(self._whale_hits.get(ev.mint, set()))
        if wallet_buy is not None:
            whale_count = max(whale_count, self.record_whale_buy(wallet_buy))
        kol_count = len(self._kol_hits.get(ev.mint, set()))
        if kol_post is not None:
            kol_count = max(kol_count, self.record_kol_post(ev.mint, kol_post))

        signal: AlphaSignal = score_alpha(ev, self.cfg, whale_buys=whale_count, kol_mentions=kol_count)
        ev.alpha = signal
        if signal.strategy == "SKIP" or signal.position_sol <= 0:
            log.info("ALPHA SKIP %s (score %.1f < %.1f): %s",
                     ev.pair.symbol, signal.total_score, self.cfg.min_alpha_score, ", ".join(signal.reasons))
            return None

        avail = self._available_bankroll_sol()
        size_sol = min(signal.position_sol, avail)
        if size_sol < 0.02:
            log.warning("SKIP %s: insufficient available bankroll (%.4f SOL)", ev.pair.symbol, avail)
            return None

        sol_usd = await self.get_sol_usd()
        res: ExecutionResult = await self.executor.buy(
            ev.mint,
            size_sol,
            fallback_price_usd=ev.pair.price_usd,
            sol_usd=sol_usd,
        )
        if not res.ok:
            log.warning("BUY FAILED %s: %s", ev.pair.symbol, res.error)
            return None

        entry_price = res.price_usd or ev.pair.price_usd or 0.0
        tid = extract_tweet_id(kol_post) if kol_post is not None else None
        pos = Position(
            mint=ev.mint,
            symbol=ev.pair.symbol,
            strategy=signal.strategy,
            mode=res.mode,
            status="open",
            alpha_score=signal.total_score,
            entry_sol=res.sol_amount,
            remaining_cost_sol=res.sol_amount,
            realized_sol=0.0,
            token_amount=res.token_amount,
            initial_token_amount=res.token_amount,
            entry_price_usd=entry_price,
            current_price_usd=entry_price,
            peak_price_usd=entry_price,
            entry_liquidity_usd=ev.pair.liquidity_usd,
            opened_at=time.time(),
            kol_handle=kol_post.handle.lstrip("@") if kol_post and kol_post.handle else None,
            kol_tweet_id=tid,
            kol_url=kol_post.url if kol_post else None,
        )
        self._positions[ev.mint] = pos
        self.state.upsert_position(pos.to_db_row())
        self.state.record_trade(asdict(TradeRecord(
            mint=ev.mint,
            symbol=pos.symbol,
            side="BUY",
            mode=res.mode,
            strategy=pos.strategy,
            sol_amount=res.sol_amount,
            token_amount=res.token_amount,
            price_usd=entry_price,
            pnl_sol=None,
            pnl_pct=None,
            reason=f"alpha={signal.total_score:.1f} ({', '.join(signal.reasons[:3])})",
            tx_sig=res.tx_sig,
            ts=pos.opened_at,
        )))

        if tid and kol_post is not None:
            self.kol_watchdog.watch(ev.mint, tid, kol_post.handle, kol_post.url)

        tag = "PAPER" if res.mode == "paper" else "LIVE"
        kol_line = f"\n👁️ KOL Watchdog armed on @{pos.kol_handle} (tweet {tid})" if tid else ""
        await self.on_alert(
            f"🟢 <b>[{tag} {pos.strategy}] BOUGHT {pos.symbol}</b>\n"
            f"<code>{pos.mint}</code>\n"
            f"Size: {pos.entry_sol:.3f} SOL · Alpha: {pos.alpha_score:.1f}/100 · Slip: {res.slippage_pct:.1f}%\n"
            f"Signals: {', '.join(signal.reasons[:4])}{kol_line}"
        )
        return pos

    async def sell_fraction(
        self,
        mint: str,
        fraction: float,
        reason: str,
        *,
        current_price_usd: float | None = None,
        emergency: bool = False,
    ) -> ExecutionResult | None:
        async with self._mint_lock(mint):
            return await self._sell_fraction_locked(
                mint, fraction, reason, current_price_usd=current_price_usd, emergency=emergency,
            )

    async def _sell_fraction_locked(
        self,
        mint: str,
        fraction: float,
        reason: str,
        *,
        current_price_usd: float | None = None,
        emergency: bool = False,
    ) -> ExecutionResult | None:
        pos = self._positions.get(mint)
        if pos is None or pos.status != "open":
            return None
        fraction = min(1.0, max(0.0, fraction))
        if fraction <= 0.0:
            return None

        sell_tokens = pos.token_amount * fraction
        price = current_price_usd if current_price_usd is not None else pos.current_price_usd
        sol_usd = await self.get_sol_usd()
        res = await self.executor.sell(
            mint,
            sell_tokens,
            fallback_price_usd=price,
            sol_usd=sol_usd,
            emergency=emergency,
        )
        if not res.ok:
            log.error("SELL FAILED %s (%s): %s", pos.symbol, reason, res.error)
            return res

        cost_portion = pos.remaining_cost_sol * fraction
        pnl_sol = res.sol_amount - cost_portion
        pnl_pct = (pnl_sol / cost_portion * 100.0) if cost_portion > 0 else 0.0

        pos.realized_sol += res.sol_amount
        pos.remaining_cost_sol = max(0.0, pos.remaining_cost_sol - cost_portion)
        pos.token_amount = max(0.0, pos.token_amount - sell_tokens)
        if price:
            pos.current_price_usd = price

        closed = fraction >= 0.999 or pos.token_amount <= pos.initial_token_amount * 0.01
        if closed:
            pos.status = "closed"
            pos.token_amount = 0.0
            pos.remaining_cost_sol = 0.0
            pos.closed_at = time.time()
            pos.close_reason = reason
            self.kol_watchdog.unwatch_mint(mint)

        self.state.upsert_position(pos.to_db_row())
        self.state.record_trade(asdict(TradeRecord(
            mint=mint,
            symbol=pos.symbol,
            side="SELL",
            mode=res.mode,
            strategy=pos.strategy,
            sol_amount=res.sol_amount,
            token_amount=sell_tokens,
            price_usd=res.price_usd or price,
            pnl_sol=round(pnl_sol, 6),
            pnl_pct=round(pnl_pct, 2),
            reason=reason,
            tx_sig=res.tx_sig,
            ts=time.time(),
        )))

        icon = "🚨" if emergency else ("💰" if pnl_sol >= 0 else "🔴")
        tag = "PAPER" if res.mode == "paper" else "LIVE"
        pct_sold = int(round(fraction * 100))
        await self.on_alert(
            f"{icon} <b>[{tag} {pos.strategy}] SOLD {pct_sold}% {pos.symbol}</b>\n"
            f"Reason: {reason}\n"
            f"Received: {res.sol_amount:.3f} SOL · Trade PnL: {pnl_sol:+.3f} SOL ({pnl_pct:+.1f}%)\n"
            f"Total Position PnL: {pos.total_pnl_sol:+.3f} SOL ({pos.total_pnl_pct:+.1f}%)"
        )
        return res

    async def emergency_liquidate(self, mint: str, reason: str) -> ExecutionResult | None:
        """Immediate 100% emergency market exit (used by KOL delete watchdog, LP drain, or panic button)."""
        log.warning("🚨 EMERGENCY LIQUIDATE %s: %s", mint, reason)
        return await self.sell_fraction(mint, 1.0, reason, emergency=True)

    async def evaluate_open_position(self, pos: Position, pair: PairInfo, now: float | None = None) -> None:
        now = now or time.time()
        if pair.price_usd and pair.price_usd > 0:
            pos.current_price_usd = pair.price_usd
            if pair.price_usd > pos.peak_price_usd:
                pos.peak_price_usd = pair.price_usd

        # 1. Mid-trade rug protection: liquidity suddenly pulled!
        if pos.entry_liquidity_usd > 0 and pair.liquidity_usd > 0:
            lp_drop_pct = (1.0 - pair.liquidity_usd / pos.entry_liquidity_usd) * 100.0
            if lp_drop_pct >= self.cfg.emergency_lp_drop_pct:
                await self.emergency_liquidate(
                    pos.mint,
                    f"MID-TRADE LP DRAIN (-{lp_drop_pct:.1f}% liquidity pulled)",
                )
                return

        profile = self.profile_for(pos.strategy)
        pnl_pct = pos.unrealized_pnl_pct

        # 2. Hard Stop-Loss (moves up to breakeven -2% once TP1 is hit!)
        effective_sl = -2.0 if pos.tp1_hit else -abs(profile.hard_stop_loss_pct)
        if pnl_pct <= effective_sl:
            await self.sell_fraction(
                pos.mint, 1.0,
                f"stop-loss ({pnl_pct:+.1f}% <= {effective_sl:+.1f}%)",
                current_price_usd=pos.current_price_usd,
            )
            return

        # 3. TP1 Ladder
        if not pos.tp1_hit and pnl_pct >= profile.tp1_pct:
            pos.tp1_hit = True
            await self.sell_fraction(
                pos.mint, profile.tp1_sell_fraction,
                f"TP1 hit ({pnl_pct:+.1f}% >= +{profile.tp1_pct:g}%)",
                current_price_usd=pos.current_price_usd,
            )
            if pos.status != "open":
                return

        # 4. TP2 Ladder
        if pos.tp1_hit and not pos.tp2_hit and pnl_pct >= profile.tp2_pct:
            pos.tp2_hit = True
            await self.sell_fraction(
                pos.mint, profile.tp2_sell_fraction,
                f"TP2 hit ({pnl_pct:+.1f}% >= +{profile.tp2_pct:g}%)",
                current_price_usd=pos.current_price_usd,
            )
            if pos.status != "open":
                return

        # 5. Velocity-Aware Trailing Stop (active once in profit > 12% or after TP1)
        if pos.peak_price_usd > pos.entry_price_usd and (pos.tp1_hit or (pos.peak_price_usd / pos.entry_price_usd - 1.0) >= 0.12):
            trail_pct = profile.trailing_stop_pct
            txns_m5 = pair.buys_m5 + pair.sells_m5
            if txns_m5 >= 8 and (pair.buys_m5 / txns_m5) < self.cfg.momentum_stall_buy_ratio:
                trail_pct *= 0.65  # tighten trail automatically when buyer velocity stalls!
            drawdown_from_peak = (1.0 - pos.current_price_usd / pos.peak_price_usd) * 100.0
            if drawdown_from_peak >= trail_pct:
                await self.sell_fraction(
                    pos.mint, 1.0,
                    f"trailing stop (-{drawdown_from_peak:.1f}% from peak, trail {trail_pct:.1f}%)",
                    current_price_usd=pos.current_price_usd,
                )
                return

        # 6. Scalp Max-Hold Timeout (exit dead money if TP1 never hit)
        if profile.max_hold_minutes is not None and not pos.tp1_hit:
            held_min = (now - pos.opened_at) / 60.0
            if held_min >= profile.max_hold_minutes:
                await self.sell_fraction(
                    pos.mint, 1.0,
                    f"scalp timeout ({held_min:.0f}m >= {profile.max_hold_minutes:g}m, PnL {pnl_pct:+.1f}%)",
                    current_price_usd=pos.current_price_usd,
                )
                return

        self.state.upsert_position(pos.to_db_row())

    async def check_positions_once(self) -> None:
        open_pos = self.open_positions()
        if not open_pos:
            return
        pairs_map = await self.dex.pairs_for([p.mint for p in open_pos])
        for pos in open_pos:
            pairs = pairs_map.get(pos.mint) or []
            if not pairs:
                continue
            try:
                await self.evaluate_open_position(pos, pairs[0])
            except Exception:
                log.exception("monitoring position %s failed", pos.symbol)

    async def run(self, stop: asyncio.Event) -> None:
        while not stop.is_set():
            try:
                await self.check_positions_once()
            except Exception:
                log.exception("position monitor loop failed")
            try:
                await asyncio.wait_for(stop.wait(), timeout=self.cfg.monitor_interval_sec)
            except asyncio.TimeoutError:
                pass

    def stats(self) -> dict:
        all_pos = [Position.from_db_row(r) for r in self.state.load_positions()]
        open_p = [p for p in all_pos if p.status == "open"]
        closed_p = [p for p in all_pos if p.status == "closed"]
        realized_pnl = sum(p.realized_sol - p.entry_sol for p in closed_p)
        unrealized_pnl = sum(p.total_pnl_sol for p in open_p)
        wins = [p for p in closed_p if (p.realized_sol - p.entry_sol) > 0]
        losses = [p for p in closed_p if (p.realized_sol - p.entry_sol) <= 0]
        gross_win = sum(p.realized_sol - p.entry_sol for p in wins)
        gross_loss = abs(sum(p.realized_sol - p.entry_sol for p in losses))
        return {
            "enabled": self.cfg.enabled,
            "mode": self.cfg.mode,
            "kill_switch": self.kill_switch,
            "starting_bankroll_sol": self.cfg.starting_bankroll_sol,
            "available_sol": round(self._available_bankroll_sol(), 4),
            "open_positions": len(open_p),
            "closed_positions": len(closed_p),
            "realized_pnl_sol": round(realized_pnl, 4),
            "unrealized_pnl_sol": round(unrealized_pnl, 4),
            "total_pnl_sol": round(realized_pnl + unrealized_pnl, 4),
            "win_rate_pct": round(len(wins) / len(closed_p) * 100.0, 1) if closed_p else 0.0,
            "profit_factor": round(gross_win / gross_loss, 2) if gross_loss > 0 else (99.0 if gross_win > 0 else 0.0),
            "daily_pnl_sol": round(self.daily_realized_pnl_sol(), 4),
            "armed_kol_watches": len(self.kol_watchdog.active_watches()),
        }
