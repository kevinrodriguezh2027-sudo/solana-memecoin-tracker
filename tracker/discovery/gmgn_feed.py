"""GMGN smart-money & trending token discovery poller."""
from __future__ import annotations

import asyncio
import logging
from typing import Awaitable, Callable

import httpx

from ..config import GmgnDiscoveryConfig
from ..filters.gmgn import fetch_gmgn_trending
from ..models import Candidate

log = logging.getLogger("discovery.gmgn")


async def poll_gmgn(
    client: httpx.AsyncClient,
    cfg: GmgnDiscoveryConfig,
    on_candidate: Callable[[Candidate], Awaitable[None]],
    stop: asyncio.Event,
) -> None:
    while not stop.is_set():
        try:
            mints = await fetch_gmgn_trending(client, timeframe=cfg.timeframe, limit=cfg.limit)
            for mint, detail in mints:
                await on_candidate(Candidate(mint=mint, source="gmgn", detail=detail))
        except Exception:
            log.exception("GMGN discovery poll failed")
        try:
            await asyncio.wait_for(stop.wait(), timeout=cfg.poll_interval_sec)
        except asyncio.TimeoutError:
            pass
