"""End-to-end tests for anti-rug checks, honeypot simulation, KOL delete liquidation, and trading engine."""
from __future__ import annotations

import time

import httpx
import pytest

from tracker.config import FilterConfig, KolWatchdogConfig, TradingConfig, load_config
from tracker.filters import checks
from tracker.filters.gmgn import GmgnReport, parse_gmgn_report
from tracker.filters.honeypot import HoneypotResult, simulate_honeypot
from tracker.models import Candidate, CheckResult, Evaluation, PairInfo, SocialPost
from tracker.social.kol_watchdog import KolWatchdog, is_delete_event
from tracker.state import State
from tracker.trading.engine import TradingEngine
from tracker.trading.executor import ExecutionResult
from tracker.trading.scoring import score_alpha


def _pair(**kw) -> PairInfo:
    defaults = dict(
        pair_address="PAIR_VAULT",
        dex_id="raydium",
        url="https://dexscreener.com/solana/PAIR_VAULT",
        symbol="ALPHA",
        name="Alpha Coin",
        quote_symbol="SOL",
        price_usd=0.001,
        liquidity_usd=40_000.0,
        fdv_usd=150_000.0,
        market_cap_usd=150_000.0,
        volume_m5=8_000.0,
        volume_h1=45_000.0,
        volume_h24=90_000.0,
        buys_h1=180,
        sells_h1=90,
        created_at_ms=int((time.time() - 600) * 1000),
        buys_m5=35,
        sells_m5=10,
        price_change_m5=14.0,
        price_change_h1=42.0,
        boosts_active=1,
    )
    defaults.update(kw)
    return PairInfo(**defaults)


def _passing_eval(pair: PairInfo | None = None, *, gmgn: GmgnReport | None = None) -> Evaluation:
    p = pair or _pair()
    return Evaluation(
        mint="MINT_ALPHA_11111111111111111111111111111111",
        candidate=Candidate("MINT_ALPHA_11111111111111111111111111111111", "dexscreener", "boosts"),
        pair=p,
        all_pairs=[p],
        checks=[CheckResult("pair", True, "ok"), CheckResult("rugcheck", True, "ok")],
        top10_pct=14.0,
        max_holder_pct=3.5,
        wash_trading_pct=12.0,
        gmgn=gmgn,
        honeypot=HoneypotResult(True, True, 2.1, 0.8, 1.3, "round-trip loss 2.1%"),
    )


class FakeExecutor:
    def __init__(self, fill_multiplier: float = 1.0):
        self.fill_multiplier = fill_multiplier
        self.buys: list[tuple[str, float]] = []
        self.sells: list[tuple[str, float, bool]] = []

    async def buy(self, mint: str, sol_amount: float, *, fallback_price_usd=None, sol_usd=None) -> ExecutionResult:
        self.buys.append((mint, sol_amount))
        price = fallback_price_usd or 0.001
        sol_price = sol_usd or 200.0
        tokens = (sol_amount * sol_price) / price
        return ExecutionResult(True, "paper", "BUY", mint, sol_amount, tokens, price, 0.5, "fake-buy-tx")

    async def sell(self, mint: str, token_amount: float, *, fallback_price_usd=None, sol_usd=None,
                   emergency: bool = False) -> ExecutionResult:
        self.sells.append((mint, token_amount, emergency))
        price = (fallback_price_usd or 0.001) * self.fill_multiplier
        sol_price = sol_usd or 200.0
        sol_out = (token_amount * price) / sol_price
        return ExecutionResult(True, "paper", "SELL", mint, sol_out, token_amount, price, 1.0, "fake-sell-tx")


# ---- 1. Anti-rug checks matching every red flag ----

def test_dev_early_dump_32pct_in_3min_rejected():
    cfg = FilterConfig()
    report = parse_gmgn_report("MINT1", {
        "data": {"token": {"dev_sold_pct": 0.32, "dev_sold_within_min": 3, "creator_token_status": "creator_sell"}}
    })
    assert report is not None
    res = checks.check_dev_dump(report, cfg)
    assert res is not None
    assert not res.passed
    assert "32.0%" in res.detail
    assert "3m" in res.detail


def test_single_whale_stockpiled_25pct_rejected():
    cfg = FilterConfig(max_single_holder_pct=10.0)
    holders = [
        ("PAIR_VAULT", "POOL_OWNER", 500_000.0),  # excluded pool
        ("WHALE_ACCT", "WHALE_OWNER", 250_000.0),  # 25% stockpile!
        ("NORM_ACCT", "NORM_OWNER", 10_000.0),
    ]
    pct = checks.max_single_holder_pct(holders, 1_000_000.0, {"POOL_OWNER"}, {"PAIR_VAULT"})
    assert pct == pytest.approx(25.0)
    res = checks.check_single_holder(pct, cfg)
    assert not res.passed
    assert "25.0%" in res.detail


def test_wash_trading_65pct_rejected():
    cfg = FilterConfig(max_wash_trading_pct=45.0)
    # High churn (15x liq) + 50/50 mirrored buy/sell + tiny 2% price change -> wash-trading heuristic fires
    washy_pair = _pair(
        liquidity_usd=20_000.0,
        volume_h1=300_000.0,
        buys_h1=250,
        sells_h1=250,
        price_change_h1=2.0,
    )
    est = checks.estimate_wash_trading_pct(washy_pair)
    assert est >= 65.0
    res = checks.check_wash_trading(est, cfg)
    assert res is not None and not res.passed

    # Also verify direct GMGN 65% wash signal
    gmgn = GmgnReport(mint="MINT1", wash_trading_pct=65.0)
    assert checks.estimate_wash_trading_pct(_pair(), gmgn) >= 65.0


@pytest.mark.asyncio
async def test_jupiter_honeypot_simulation_catches_unsellable_and_high_tax():
    def handler(request: httpx.Request) -> httpx.Response:
        in_mint = request.url.params.get("inputMint")
        if in_mint == "So11111111111111111111111111111111111111112":
            return httpx.Response(200, json={"outAmount": "1000000000", "priceImpactPct": "0.01"})
        # Sell route fails -> honeypot!
        return httpx.Response(400, json={"error": "Could not find any route"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        hp = await simulate_honeypot(client, "HONEYPOT_MINT", probe_sol=0.1)
    assert hp is not None
    assert hp.is_honeypot
    res = checks.check_honeypot(hp, None, FilterConfig())
    assert res is not None and not res.passed


def test_config_yaml_loads_cleanly():
    cfg = load_config("config.yaml", env_file=None)
    assert cfg.trading.mode == "paper"
    assert cfg.social.kol_watchdog.liquidate_on_delete is True
    assert cfg.filters.honeypot.enabled is True
    assert cfg.filters.gmgn.max_dev_sold_pct == 15


# ---- 2. Alpha scoring: SKIP vs SCALP vs HOLD ----

def test_alpha_scoring_separates_scalp_and_conviction_hold():
    cfg = TradingConfig(min_alpha_score=55.0, hold_narrative_threshold=78.0)

    # Fast early momentum without KOL/smart-money backing -> SCALP
    ev_scalp = _passing_eval(_pair(boosts_active=0))
    sig_scalp = score_alpha(ev_scalp, cfg, whale_buys=0, kol_mentions=0)
    assert sig_scalp.strategy == "SCALP"
    assert sig_scalp.position_sol >= cfg.base_position_sol

    # Strong narrative + smart-money + KOL backing -> HOLD with larger size
    ev_hold = _passing_eval(
        _pair(boosts_active=3),
        gmgn=GmgnReport(mint="M", smart_money_buys=6, holder_count=900, cto_flag=True),
    )
    sig_hold = score_alpha(ev_hold, cfg, whale_buys=2, kol_mentions=2)
    assert sig_hold.strategy == "HOLD"
    assert sig_hold.total_score >= 78.0
    assert sig_hold.position_sol > sig_scalp.position_sol


# ---- 3. KOL Tweet-Delete Instant Liquidation (J7 live + X poller) ----

@pytest.mark.asyncio
async def test_kol_delete_j7_event_liquidates_immediately():
    state = State(":memory:")
    alerts: list[str] = []
    executor = FakeExecutor()

    async def on_alert(msg: str) -> None:
        alerts.append(msg)

    async def sol_usd() -> float:
        return 200.0

    async with httpx.AsyncClient() as client:
        engine_holder: list[TradingEngine] = []

        async def on_del(watch, reason: str) -> None:
            await engine_holder[0].emergency_liquidate(watch.mint, reason)

        watchdog = KolWatchdog(KolWatchdogConfig(), client, on_del)
        engine = TradingEngine(TradingConfig(), None, state, executor, watchdog, on_alert, sol_usd)  # type: ignore[arg-type]
        engine_holder.append(engine)

        kol_post = SocialPost(
            id="999888777",
            event="tweet",
            handle="big_kol",
            text="aping MINT_ALPHA_11111111111111111111111111111111",
            url="https://x.com/big_kol/status/999888777",
            created_at="2026-12-13",
            post_type="TWEET",
        )
        pos = await engine.consider_entry(_passing_eval(), kol_post=kol_post)
        assert pos is not None
        assert len(watchdog.active_watches()) == 1

        # KOL deletes their tweet -> live J7 delete event arrives!
        delete_post = SocialPost(
            id="999888777",
            event="tweet_delete",
            handle="big_kol",
            text="",
            url="https://x.com/big_kol/status/999888777",
            created_at="",
            post_type="DELETE",
        )
        assert is_delete_event(delete_post)
        triggered = await watchdog.handle_j7_post(delete_post)
        assert len(triggered) == 1
        assert len(engine.open_positions()) == 0
        assert len(executor.sells) == 1
        assert executor.sells[0][2] is True  # emergency=True
        assert any("KOL" in a and "deleted" in a for a in alerts)
    state.close()


@pytest.mark.asyncio
async def test_kol_delete_poller_tombstone_liquidates_immediately():
    state = State(":memory:")
    executor = FakeExecutor()

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"__typename": "TweetTombstone"})

    async def noop_alert(_msg: str) -> None:
        pass

    async def sol_usd() -> float:
        return 200.0

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        engine_holder: list[TradingEngine] = []

        async def on_del(watch, reason: str) -> None:
            await engine_holder[0].emergency_liquidate(watch.mint, reason)

        watchdog = KolWatchdog(KolWatchdogConfig(), client, on_del)
        engine = TradingEngine(TradingConfig(), None, state, executor, watchdog, noop_alert, sol_usd)  # type: ignore[arg-type]
        engine_holder.append(engine)

        kol_post = SocialPost(
            id="123456789", event="tweet", handle="shiller",
            text="check this coin", url="https://x.com/shiller/status/123456789",
            created_at="", post_type="TWEET",
        )
        pos = await engine.consider_entry(_passing_eval(), kol_post=kol_post)
        assert pos is not None

        triggered = await watchdog.poll_once()
        assert len(triggered) == 1
        assert len(engine.open_positions()) == 0
        assert executor.sells[0][2] is True
    state.close()


# ---- 4. Mid-trade LP drain + TP1 ladder + Trailing Stop ----

@pytest.mark.asyncio
async def test_mid_trade_lp_drain_triggers_emergency_exit():
    state = State(":memory:")
    executor = FakeExecutor()

    async def noop(_msg: str) -> None:
        pass

    async def sol_usd() -> float:
        return 200.0

    async with httpx.AsyncClient() as client:
        watchdog = KolWatchdog(KolWatchdogConfig(), client, lambda _w, _r: noop(""))
        engine = TradingEngine(TradingConfig(emergency_lp_drop_pct=25.0), None, state, executor, watchdog, noop, sol_usd)  # type: ignore[arg-type]
        pos = await engine.consider_entry(_passing_eval(_pair(liquidity_usd=40_000.0)))
        assert pos is not None

        # Dev pulls 35% of liquidity mid-trade -> instant emergency liquidation!
        await engine.evaluate_open_position(pos, _pair(liquidity_usd=26_000.0, price_usd=0.00095))
        assert pos.status == "closed"
        assert "LP DRAIN" in (pos.close_reason or "")
        assert executor.sells[0][2] is True
    state.close()


@pytest.mark.asyncio
async def test_tp1_ladder_and_velocity_trailing_stop():
    state = State(":memory:")
    executor = FakeExecutor()

    async def noop(_msg: str) -> None:
        pass

    async def sol_usd() -> float:
        return 200.0

    async with httpx.AsyncClient() as client:
        watchdog = KolWatchdog(KolWatchdogConfig(), client, lambda _w, _r: noop(""))
        engine = TradingEngine(TradingConfig(), None, state, executor, watchdog, noop, sol_usd)  # type: ignore[arg-type]
        pos = await engine.consider_entry(_passing_eval(_pair(price_usd=0.001, boosts_active=0)))
        assert pos is not None
        assert pos.strategy == "SCALP"

        # Price pumps +40% -> TP1 hits and sells 50%
        await engine.evaluate_open_position(pos, _pair(price_usd=0.0014, buys_m5=30, sells_m5=10))
        assert pos.tp1_hit is True
        assert pos.status == "open"
        assert len(executor.sells) == 1

        # Momentum stalls (buys_m5/txns_m5 = 20% < 38%) -> trailing stop tightens from 15% to 9.75%
        # Drawdown of 11% from peak 0.0014 -> 0.00124 exits remaining 50% in profit!
        await engine.evaluate_open_position(pos, _pair(price_usd=0.00124, buys_m5=4, sells_m5=16))
        assert pos.status == "closed"
        assert "trailing stop" in (pos.close_reason or "")
        assert pos.total_pnl_sol > 0
    state.close()
