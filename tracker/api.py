"""Lightweight HTTP JSON API for live trading telemetry, equity curve, positions, KOL watches, and panic liquidation."""
from __future__ import annotations

import asyncio
import hmac
import logging
import time
from dataclasses import asdict

from aiohttp import web

from .config import ApiConfig
from .feed_store import LiveFeedStore
from .social.kol_watchdog import KolWatchdog
from .state import State
from .trading.engine import TradingEngine

log = logging.getLogger("api")


def _make_auth_middleware(auth_token: str, host: str):
    is_loopback = host in ("127.0.0.1", "localhost", "::1")

    @web.middleware
    async def _auth_middleware(request: web.Request, handler):
        if request.method == "OPTIONS":
            return await handler(request)
        if not is_loopback and not auth_token:
            return web.json_response(
                {"ok": False, "error": "API_AUTH_TOKEN is required when binding to a non-loopback host"},
                status=403,
            )
        require_auth = bool(auth_token) and (request.method != "GET" or not is_loopback)
        if require_auth:
            header = request.headers.get("Authorization", "")
            expected = f"Bearer {auth_token}"
            if not hmac.compare_digest(header, expected):
                return web.json_response({"ok": False, "error": "unauthorized"}, status=401)
        return await handler(request)

    return _auth_middleware


@web.middleware
async def _cors_middleware(request: web.Request, handler):
    if request.method == "OPTIONS":
        resp = web.Response(status=204)
    else:
        resp = await handler(request)
    resp.headers["Access-Control-Allow-Origin"] = "*"
    resp.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    resp.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
    return resp


def _equity_curve(engine: TradingEngine, state: State) -> list[dict]:
    """Build chronological account-balance curve (in SOL) from starting bankroll + realized fills + live mark."""
    start = engine.cfg.starting_bankroll_sol
    trades = list(reversed(state.list_trades(limit=500)))
    points: list[dict] = [{"ts": 0, "balance_sol": round(start, 4), "label": "Start"}]
    bal = start
    for t in trades:
        if t.get("side") == "SELL" and t.get("pnl_sol") is not None:
            bal += float(t["pnl_sol"])
            points.append({
                "ts": int(float(t["ts"]) * 1000),
                "balance_sol": round(bal, 4),
                "label": f"{t['symbol']} ({float(t['pnl_sol']):+.3f})",
            })
    stats = engine.stats()
    live_bal = round(start + float(stats["total_pnl_sol"]), 4)
    if len(points) == 1 or abs(points[-1]["balance_sol"] - live_bal) > 1e-4:
        points.append({"ts": int(time.time() * 1000), "balance_sol": live_bal, "label": "Now"})
    return points


def build_api_app(
    engine: TradingEngine,
    watchdog: KolWatchdog,
    state: State,
    *,
    feed: LiveFeedStore | None = None,
    auth_token: str = "",
    host: str = "127.0.0.1",
) -> web.Application:
    app = web.Application(middlewares=[_cors_middleware, _make_auth_middleware(auth_token, host)])

    async def snapshot(_req: web.Request) -> web.Response:
        if feed is None:
            return web.json_response({"tokens": [], "posts": [], "trades": [], "alerts": [], "solUsd": None, "config": {}})
        return web.json_response(feed.snapshot())

    async def events(req: web.Request) -> web.Response:
        if feed is None:
            return web.json_response([])
        try:
            since = int(req.query.get("since", "0"))
        except ValueError:
            since = 0
        return web.json_response(feed.events_since(since))

    async def status(_req: web.Request) -> web.Response:
        return web.json_response(engine.stats())

    async def terminal(_req: web.Request) -> web.Response:
        return web.json_response({
            "stats": engine.stats(),
            "equity_curve": _equity_curve(engine, state),
            "positions": state.load_positions(),
            "trades": state.list_trades(limit=100),
            "kol_watches": [asdict(w) for w in watchdog.active_watches()],
        })

    async def positions(req: web.Request) -> web.Response:
        st = req.query.get("status")
        rows = state.load_positions(status=st if st in ("open", "closed") else None)
        return web.json_response({"positions": rows})

    async def trades(req: web.Request) -> web.Response:
        try:
            limit = min(500, max(1, int(req.query.get("limit", "100"))))
        except ValueError:
            limit = 100
        return web.json_response({"trades": state.list_trades(limit=limit)})

    async def kol_watches(_req: web.Request) -> web.Response:
        return web.json_response({"watches": [asdict(w) for w in watchdog.active_watches()]})

    async def liquidate(req: web.Request) -> web.Response:
        mint = req.match_info["mint"]
        res = await engine.emergency_liquidate(mint, "manual API panic liquidation")
        if res is None:
            return web.json_response({"ok": False, "error": "no open position for mint"}, status=404)
        return web.json_response({"ok": res.ok, "sol_amount": res.sol_amount, "tx_sig": res.tx_sig, "error": res.error})

    async def toggle_kill_switch(req: web.Request) -> web.Response:
        body = await req.json() if req.can_read_body else {}
        if "enabled" in body:
            engine.kill_switch = bool(body["enabled"])
        else:
            engine.kill_switch = not engine.kill_switch
        return web.json_response({"kill_switch": engine.kill_switch})

    app.router.add_get("/api/snapshot", snapshot)
    app.router.add_get("/api/events", events)
    app.router.add_get("/api/status", status)
    app.router.add_get("/api/terminal", terminal)
    app.router.add_get("/api/positions", positions)
    app.router.add_get("/api/trades", trades)
    app.router.add_get("/api/kol-watches", kol_watches)
    app.router.add_post("/api/liquidate/{mint}", liquidate)
    app.router.add_post("/api/kill-switch", toggle_kill_switch)
    return app


async def serve_api(
    cfg: ApiConfig,
    engine: TradingEngine,
    watchdog: KolWatchdog,
    state: State,
    stop: asyncio.Event,
    *,
    feed: LiveFeedStore | None = None,
    auth_token: str = "",
) -> None:
    app = build_api_app(engine, watchdog, state, feed=feed, auth_token=auth_token, host=cfg.host)
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    site = web.TCPSite(runner, cfg.host, cfg.port)
    await site.start()
    log.info("Trading API listening on http://%s:%d/api/terminal", cfg.host, cfg.port)
    try:
        await stop.wait()
    finally:
        await runner.cleanup()
