from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Awaitable, Callable

import websockets

from ..config import HeliusWsConfig, ProgramWatch
from ..models import Candidate
from ..rpc import RpcError, SolanaRpc

log = logging.getLogger("discovery.helius")

QUOTE_MINTS = {
    "So11111111111111111111111111111111111111112",  # wSOL
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",  # USDC
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB",  # USDT
}


def log_matches(logs: list[str], watch: ProgramWatch) -> bool:
    for line in logs:
        if watch.match == "exact" and line == watch.log_match:
            return True
        if watch.match == "prefix" and line.startswith(watch.log_match):
            return True
        if watch.match == "contains" and watch.log_match in line:
            return True
    return False


def new_mints_from_tx(tx: dict[str, Any]) -> list[str]:
    """Token mints in a pool-creation transaction, minus SOL/USDC/USDT."""
    meta = tx.get("meta") or {}
    mints: list[str] = []
    for bal in (meta.get("postTokenBalances") or []) + (meta.get("preTokenBalances") or []):
        mint = bal.get("mint")
        if mint and mint not in QUOTE_MINTS and mint not in mints:
            mints.append(mint)
    return mints


async def stream_new_pools(
    ws_url: str | None,
    rpc: SolanaRpc,
    cfg: HeliusWsConfig,
    submit: Callable[[Candidate], Awaitable[None]],
    stop: asyncio.Event,
) -> None:
    if not ws_url:
        log.warning("Helius websocket discovery is on but HELIUS_API_KEY is not set, skipping it")
        return
    if not cfg.programs:
        log.warning("Helius websocket discovery has no programs configured, skipping it")
        return

    sem = asyncio.Semaphore(cfg.max_concurrent_tx_fetches)
    pending: set[asyncio.Task] = set()
    backoff = 1.0

    async def handle(signature: str, watch: ProgramWatch) -> None:
        async with sem:
            for attempt in range(3):
                try:
                    tx = await rpc.get_transaction(signature)
                except RpcError as e:
                    log.warning("getTransaction %s failed: %s", signature, e)
                    return
                if tx:
                    break
                await asyncio.sleep(1.5 * (attempt + 1))  # not yet visible at confirmed on this node
            else:
                log.debug("transaction %s not found, skipping", signature)
                return
        for mint in new_mints_from_tx(tx):
            log.info("new %s pool: %s (tx %s)", watch.name, mint, signature)
            await submit(Candidate(mint=mint, source="helius", detail=watch.name))

    while not stop.is_set():
        try:
            async with websockets.connect(ws_url, ping_interval=30, ping_timeout=30, max_size=2**22) as ws:
                subs: dict[int, ProgramWatch] = {}
                for i, watch in enumerate(cfg.programs, start=1):
                    await ws.send(json.dumps({
                        "jsonrpc": "2.0", "id": i, "method": "logsSubscribe",
                        "params": [{"mentions": [watch.program_id]}, {"commitment": "confirmed"}],
                    }))
                pending_ids = {i: w for i, w in enumerate(cfg.programs, start=1)}
                log.info("connected to Helius websocket, watching %d program(s)", len(cfg.programs))
                backoff = 1.0
                async for raw in ws:
                    if stop.is_set():
                        break
                    msg = json.loads(raw)
                    if "id" in msg and msg.get("id") in pending_ids:
                        watch = pending_ids.pop(msg["id"])
                        if "result" in msg:
                            subs[msg["result"]] = watch
                            log.debug("subscribed to %s (sub %s)", watch.name, msg["result"])
                        else:
                            log.error("subscribe to %s failed: %s", watch.name, msg.get("error"))
                        continue
                    params = msg.get("params") or {}
                    watch = subs.get(params.get("subscription"))
                    value = ((params.get("result") or {}).get("value")) or {}
                    if not watch or value.get("err") is not None:
                        continue
                    if log_matches(value.get("logs") or [], watch):
                        task = asyncio.create_task(handle(value["signature"], watch))
                        pending.add(task)
                        task.add_done_callback(pending.discard)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            log.warning("Helius websocket dropped (%s), reconnecting in %.0fs", e, backoff)
            try:
                await asyncio.wait_for(stop.wait(), timeout=backoff)
            except asyncio.TimeoutError:
                pass
            backoff = min(backoff * 2, 60)
