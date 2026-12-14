from __future__ import annotations

import asyncio
import logging
import signal
import time

import httpx

from .alerts.format import social_alert, token_alert, wallet_buy_alert
from .alerts.telegram import Alerter
from .api import serve_api
from .config import Config
from .discovery.dexscreener import DexScreener, poll_dexscreener
from .discovery.gmgn_feed import poll_gmgn
from .discovery.helius_ws import stream_new_pools
from .feed_store import LiveFeedStore
from .filters.pipeline import TokenEvaluator, log_evaluation
from .http import HttpError, request_json
from .models import Candidate, Evaluation, SocialPost, WalletBuy
from .rpc import SolanaRpc
from .social.filters import SocialFilter
from .social.j7_feed import J7Feed
from .social.kol_watchdog import KolWatch, KolWatchdog, is_delete_event
from .state import State
from .trading.engine import TradingEngine
from .trading.executor import JupiterLiveExecutor, PaperExecutor
from .wallets.watcher import WalletWatcher
from .wallets.webhook import serve_webhook

log = logging.getLogger("app")

SOL_PRICE_URL = "https://lite-api.jup.ag/price/v3?ids=So11111111111111111111111111111111111111112"


class Tracker:
    def __init__(self, cfg: Config, client: httpx.AsyncClient, state: State, alerter: Alerter):
        self.cfg = cfg
        self.client = client
        self.state = state
        self.alerter = alerter
        self.dex = DexScreener(client)
        self.rpc = SolanaRpc(client, cfg.secrets.rpc_url)
        self.evaluator = TokenEvaluator(cfg.filters, self.dex, self.rpc)
        self.feed = LiveFeedStore(cfg)
        self.social_filter = SocialFilter(cfg.social.filters)
        self.kol_watchdog = KolWatchdog(cfg.social.kol_watchdog, client, self._on_kol_deleted)
        if cfg.trading.mode == "live":
            executor: PaperExecutor | JupiterLiveExecutor = JupiterLiveExecutor(
                client,
                self.rpc,
                cfg.secrets.trading_wallet_private_key,
                slippage_bps=cfg.trading.slippage_bps,
                priority_fee_lamports=cfg.trading.priority_fee_lamports,
            )
        else:
            executor = PaperExecutor(
                client,
                slippage_bps=cfg.trading.slippage_bps,
                priority_fee_lamports=cfg.trading.priority_fee_lamports,
            )
        self.trading = TradingEngine(
            cfg.trading,
            self.dex,
            state,
            executor,
            self.kol_watchdog,
            self.alerter.send,
            self.sol_usd,
        )
        self.queue: asyncio.Queue[Candidate] = asyncio.Queue()
        self._queued: set[str] = set()
        self._rechecks: dict[str, float] = {}
        self._recheck_sources: dict[str, Candidate] = {}
        self._sol_price: tuple[float, float] | None = None

    async def _on_kol_deleted(self, watch: KolWatch, reason: str) -> None:
        await self.trading.emergency_liquidate(watch.mint, reason)

    # ---- token pipeline ----
    async def submit(self, cand: Candidate) -> None:
        status = self.state.token_status(cand.mint)
        if status and status[0] in ("accepted", "rejected"):
            return
        if cand.mint in self._queued or cand.mint in self._rechecks:
            return
        self._queued.add(cand.mint)
        await self.queue.put(cand)

    async def process(self, cand: Candidate) -> Evaluation:
        ev = await self.evaluator.evaluate(cand)
        log_evaluation(ev)
        checks_done = (self.state.token_status(cand.mint) or ("", 0))[1] + 1
        if ev.passed:
            self.feed.record_evaluation(ev, cand.source, status="passed")
            self.state.record_token(cand.mint, "accepted", ev.summary(), cand.source)
            await self.alerter.send(token_alert(ev))
            sym = ev.pair.symbol if ev.pair else cand.mint[:6]
            self.feed.record_alert("token", f"PASSED {sym}", ev.summary(), mint=cand.mint)
            await self.trading.consider_entry(ev)
        elif ev.retryable and checks_done < self.cfg.filters.max_rechecks:
            self.feed.record_evaluation(ev, cand.source, status="deferred")
            self.state.record_token(cand.mint, "pending", ev.summary(), cand.source)
            self._rechecks[cand.mint] = time.time() + self.cfg.filters.recheck_interval_sec
            self._recheck_sources[cand.mint] = cand
        else:
            if ev.retryable:
                log.info("REJECT %s: still failing after %d checks", cand.mint, checks_done)
            self.feed.record_evaluation(ev, cand.source, status="rejected")
            self.state.record_token(cand.mint, "rejected", ev.summary(), cand.source)
        return ev

    async def worker(self, stop: asyncio.Event) -> None:
        while not stop.is_set():
            try:
                cand = await asyncio.wait_for(self.queue.get(), timeout=1)
            except asyncio.TimeoutError:
                continue
            try:
                await self.process(cand)
            except Exception:
                log.exception("evaluating %s failed", cand.mint)
            finally:
                self._queued.discard(cand.mint)

    async def recheck_loop(self, stop: asyncio.Event) -> None:
        while not stop.is_set():
            now = time.time()
            for mint, due in list(self._rechecks.items()):
                if due <= now:
                    del self._rechecks[mint]
                    cand = self._recheck_sources.pop(mint, Candidate(mint, "recheck"))
                    self._queued.add(mint)
                    await self.queue.put(cand)
            try:
                await asyncio.wait_for(stop.wait(), timeout=5)
            except asyncio.TimeoutError:
                pass

    # ---- wallets ----
    async def sol_usd(self) -> float | None:
        if self._sol_price and time.time() - self._sol_price[1] < 60:
            self.feed.sol_usd = self._sol_price[0]
            return self._sol_price[0]
        try:
            data = await request_json(self.client, "GET", SOL_PRICE_URL, retries=1)
            price = float(next(iter(data.values()))["usdPrice"])
            self._sol_price = (price, time.time())
            self.feed.sol_usd = price
            return price
        except (HttpError, StopIteration, KeyError, TypeError, ValueError):
            pass
        # Fallback to live DexScreener WSOL pair so SOL price is always real mainnet data
        try:
            pair = await self.dex.best_pair("So11111111111111111111111111111111111111112")
            if pair and pair.price_usd:
                self._sol_price = (pair.price_usd, time.time())
                self.feed.sol_usd = pair.price_usd
                return pair.price_usd
        except Exception:
            pass
        return self._sol_price[0] if self._sol_price else None

    async def on_wallet_buy(self, buy: WalletBuy) -> None:
        self.trading.record_whale_buy(buy)
        ev = None
        if self.cfg.wallets.evaluate_bought_tokens:
            try:
                ev = await self.evaluator.evaluate(Candidate(buy.mint, "wallet", buy.label or buy.wallet),
                                                  always_check_safety=True)
                log_evaluation(ev)
            except Exception:
                log.exception("evaluating bought token %s failed", buy.mint)
        await self.alerter.send(wallet_buy_alert(buy, ev, await self.sol_usd()))
        sym = ev.pair.symbol if (ev and ev.pair) else buy.mint[:6]
        self.feed.record_wallet_buy(buy, symbol=sym)
        spend_parts = []
        if buy.sol_spent > 0:
            spend_parts.append(f"{buy.sol_spent:.2f} SOL")
        if buy.stable_spent > 0:
            spend_parts.append(f"${buy.stable_spent:,.2f} stables")
        spend_str = " + ".join(spend_parts) or "0 SOL"
        self.feed.record_alert("whale", f"{buy.label or buy.wallet[:6]} bought {sym}", spend_str, mint=buy.mint)
        if ev is not None and ev.passed:
            await self.trading.consider_entry(ev, wallet_buy=buy)

    # ---- social ----
    async def on_social_post(self, post: SocialPost, search_text: str, feed: J7Feed | None = None) -> None:
        # Sub-second KOL delete check runs BEFORE dedupe so deleted tweets liquidate instantly
        if is_delete_event(post):
            await self.kol_watchdog.handle_j7_post(post)
            return

        relevant, reasons, cas = self.social_filter.match(post, search_text)
        who = f"@{post.handle}" if post.handle else "?"
        if not relevant:
            log.debug("skip %s %s from %s: %s", post.event, post.id, who, ", ".join(reasons) or "no handle/keyword match")
            return
        key = post.raw.get("originalId") or post.id
        if not self.state.mark_seen("post", str(key)):
            log.debug("skip %s %s from %s: already alerted", post.event, post.id, who)
            return
        log.info("POST %s %s from %s matched (%s), CAs: %s", post.event, post.id, who, ", ".join(reasons),
                 ", ".join(cas) or "none")
        evals: dict[str, Evaluation] = {}
        if self.cfg.social.filters.evaluate_contract_addresses:
            for ca in cas[:3]:
                self.trading.record_kol_post(ca, post)
                try:
                    ev = await self.evaluator.evaluate(Candidate(ca, "social", who), always_check_safety=True)
                    log_evaluation(ev)
                    evals[ca] = ev
                except Exception:
                    log.exception("evaluating %s from post %s failed", ca, post.id)
        await self.alerter.send(social_alert(post, reasons, cas, evals))
        matched_handle = any(r.startswith("watched ") for r in reasons)
        matched_kw = [
            kw.strip()
            for r in reasons
            if r.startswith("keywords ")
            for kw in r[len("keywords "):].split(",")
            if kw.strip()
        ]
        self.feed.record_social_post(post, matched_handle, matched_kw, cas)
        self.feed.record_alert("social", f"{who} posted", post.text[:140], mint=cas[0] if cas else None)
        for ca, ev in evals.items():
            if ev.passed:
                await self.trading.consider_entry(ev, kol_post=post)

    # ---- run ----
    async def run(self, stop: asyncio.Event) -> None:
        cfg = self.cfg
        tasks = [asyncio.create_task(self.alerter.run(stop), name="telegram")]
        if cfg.discovery.dexscreener.enabled or cfg.discovery.helius_ws.enabled or cfg.discovery.gmgn.enabled:
            tasks += [asyncio.create_task(self.worker(stop), name="worker"),
                      asyncio.create_task(self.recheck_loop(stop), name="recheck")]
        if cfg.discovery.dexscreener.enabled:
            tasks.append(asyncio.create_task(
                poll_dexscreener(self.dex, cfg.discovery.dexscreener, self.submit, stop), name="dexscreener"))
        if cfg.discovery.gmgn.enabled:
            tasks.append(asyncio.create_task(
                poll_gmgn(self.client, cfg.discovery.gmgn, self.submit, stop), name="gmgn"))
        if cfg.discovery.helius_ws.enabled:
            tasks.append(asyncio.create_task(
                stream_new_pools(cfg.secrets.ws_url, self.rpc, cfg.discovery.helius_ws, self.submit, stop), name="helius"))
        if cfg.wallets.enabled:
            watcher = WalletWatcher(cfg.wallets, self.rpc, self.state, self.on_wallet_buy)
            if cfg.wallets.mode == "webhook":
                tasks.append(asyncio.create_task(
                    serve_webhook(watcher, cfg.wallets, cfg.secrets.helius_webhook_auth, stop), name="webhook"))
            else:
                tasks.append(asyncio.create_task(watcher.run(stop), name="wallets"))
        if cfg.social.j7.enabled:
            feed = J7Feed(cfg.social.j7, cfg.secrets.j7_jwt, cfg.env_file, self.on_social_post, self.alerter.send)
            tasks.append(asyncio.create_task(feed.run(stop), name="j7"))
        if cfg.social.kol_watchdog.enabled:
            tasks.append(asyncio.create_task(self.kol_watchdog.run(stop), name="kol_watchdog"))
        if cfg.trading.enabled:
            tasks.append(asyncio.create_task(self.trading.run(stop), name="trading"))
        if cfg.api.enabled:
            tasks.append(asyncio.create_task(
                serve_api(cfg.api, self.trading, self.kol_watchdog, self.state, stop,
                          feed=self.feed, auth_token=cfg.secrets.api_auth_token),
                name="api",
            ))

        # Prime live SOL/USD price immediately so the dashboard never shows a stale/missing SOL price
        await self.sol_usd()

        if cfg.alerts.startup_message:
            parts = [n for n, on in (
                ("DexScreener", cfg.discovery.dexscreener.enabled),
                ("GMGN", cfg.discovery.gmgn.enabled),
                ("Helius pools", cfg.discovery.helius_ws.enabled and bool(cfg.secrets.ws_url)),
                (f"{len(cfg.wallets.tracked)} wallets", cfg.wallets.enabled and bool(cfg.wallets.tracked)),
                ("J7Tracker", cfg.social.j7.enabled and bool(cfg.secrets.j7_jwt)),
                ("KOL Delete Watchdog", cfg.social.kol_watchdog.enabled),
                (f"Trading ({cfg.trading.mode.upper()})", cfg.trading.enabled),
            ) if on]
            await self.alerter.send("✅ Bot online · " + (", ".join(parts) or "nothing (check config)"))

        await stop.wait()
        await asyncio.sleep(1.5)  # let the alert queue drain
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


def install_signal_handlers(stop: asyncio.Event) -> None:
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop.set)
        except NotImplementedError:  # Windows
            pass
