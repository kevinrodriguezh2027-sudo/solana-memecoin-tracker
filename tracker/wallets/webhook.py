from __future__ import annotations

import asyncio
import hmac
import logging

from aiohttp import web

from ..config import WalletsConfig
from .parser import account_keys, signature_of
from .watcher import WalletWatcher

log = logging.getLogger("wallets.webhook")


async def serve_webhook(watcher: WalletWatcher, cfg: WalletsConfig, auth: str, stop: asyncio.Event) -> None:
    """Receive Helius "raw" webhooks for the tracked wallets instead of polling."""
    by_address = {w.address: w for w in cfg.tracked}

    async def handler(request: web.Request) -> web.Response:
        if auth and not hmac.compare_digest(request.headers.get("Authorization", ""), auth):
            log.warning("rejected webhook call with bad Authorization header from %s", request.remote)
            return web.Response(status=401)
        try:
            payload = await request.json()
        except ValueError:
            return web.Response(status=400)
        for tx in payload if isinstance(payload, list) else [payload]:
            sig = signature_of(tx)
            if sig and not watcher.state.mark_seen("sig", sig):
                continue
            for key in set(account_keys(tx)) & by_address.keys():
                await watcher.handle_tx(tx, by_address[key])
        return web.Response(text="ok")

    app = web.Application()
    app.router.add_post(cfg.webhook.path, handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, cfg.webhook.host, cfg.webhook.port)
    await site.start()
    log.info("webhook listening on http://%s:%s%s", cfg.webhook.host, cfg.webhook.port, cfg.webhook.path)
    try:
        await stop.wait()
    finally:
        await runner.cleanup()
