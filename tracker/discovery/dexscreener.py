from __future__ import annotations

import asyncio
import logging
from typing import Awaitable, Callable

import httpx

from ..config import DexScreenerConfig
from ..http import HttpError, request_json
from ..models import Candidate, PairInfo

log = logging.getLogger("discovery.dex")

TOKENS_URL = "https://api.dexscreener.com/tokens/v1/solana/{}"
BATCH = 30  # DexScreener accepts up to 30 addresses per tokens/v1 call


class DexScreener:
    def __init__(self, client: httpx.AsyncClient):
        self._client = client

    @property
    def client(self) -> httpx.AsyncClient:
        return self._client

    async def latest_solana_mints(self, feeds: list[str]) -> list[tuple[str, str]]:
        """Return (mint, feed name) for Solana tokens in DexScreener's latest feeds."""
        out: list[tuple[str, str]] = []
        seen: set[str] = set()
        for url in feeds:
            name = url.rstrip("/").split("/")[-3]
            try:
                items = await request_json(self._client, "GET", url)
            except HttpError as e:
                log.warning("feed %s failed: %s", name, e)
                continue
            for item in items if isinstance(items, list) else []:
                mint = item.get("tokenAddress")
                if item.get("chainId") == "solana" and mint and mint not in seen:
                    seen.add(mint)
                    out.append((mint, name))
        return out

    async def pairs_for(self, mints: list[str]) -> dict[str, list[PairInfo]]:
        """Fetch Solana pairs for each mint, keyed by base mint, sorted by liquidity (highest first)."""
        result: dict[str, list[PairInfo]] = {m: [] for m in mints}
        for i in range(0, len(mints), BATCH):
            chunk = mints[i : i + BATCH]
            try:
                pairs = await request_json(self._client, "GET", TOKENS_URL.format(",".join(chunk)))
            except HttpError as e:
                log.warning("pair lookup failed for %d mints: %s", len(chunk), e)
                continue
            for p in pairs if isinstance(pairs, list) else []:
                base = (p.get("baseToken") or {}).get("address")
                if p.get("chainId") == "solana" and base in result:
                    result[base].append(PairInfo.from_dexscreener(p))
        for pairs in result.values():
            pairs.sort(key=lambda p: p.liquidity_usd, reverse=True)
        return result


async def poll_dexscreener(
    dex: DexScreener,
    cfg: DexScreenerConfig,
    submit: Callable[[Candidate], Awaitable[None]],
    stop: asyncio.Event,
) -> None:
    log.info("polling %d DexScreener feed(s) every %ss", len(cfg.feeds), cfg.poll_interval_sec)
    while not stop.is_set():
        try:
            mints = await dex.latest_solana_mints(cfg.feeds)
            log.debug("dexscreener returned %d solana tokens", len(mints))
            for mint, feed in mints:
                await submit(Candidate(mint=mint, source="dexscreener", detail=feed))
        except Exception:
            log.exception("dexscreener poll failed")
        try:
            await asyncio.wait_for(stop.wait(), timeout=cfg.poll_interval_sec)
        except asyncio.TimeoutError:
            pass
