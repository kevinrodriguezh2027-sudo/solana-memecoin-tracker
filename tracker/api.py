"""Lightweight HTTP JSON API for live trading telemetry, positions, KOL watches, and panic liquidation."""
from __future__ import annotations

import asyncio
import logging
from dataclasses import asdict

from aiohttp import web

from .config import ApiConfig
from .social.kol_watchdog import KolWatchdog
from .state import State
from .trading.engine import TradingEngine

log = logging.getLogger("api")


def build_api_app(engine: TradingEngine, watchdog: KolWatchdog, state: State) -> web.Application:
    app = web.Application()

    async def status(_req: web.Request) -> web.Response:
        return web.json_response(engine.stats())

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

    app.router.add_get("/api/status", status)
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
) -> None:
    app = build_api_app(engine, watchdog, state)
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    site = web.TCPSite(runner, cfg.host, cfg.port)
    await site.start()
    log.info("Trading API listening on http://%s:%d/api/status", cfg.host, cfg.port)
    try:
        await stop.wait()
    finally:
        await runner.cleanup()
