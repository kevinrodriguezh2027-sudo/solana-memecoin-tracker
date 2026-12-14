"""KOL tweet-delete instant liquidation watchdog.

Monitors tweets/posts from KOLs that promoted tokens we hold via two independent channels:
1. Sub-second J7Tracker Socket.IO delete events (`tweet_delete`, `delete`, `deleted: true`).
2. Active X syndication + oEmbed liveness polling every few seconds.

The instant a watched KOL deletes their tweet about a coin, fires `on_deleted` so the
TradingEngine liquidates 100% of the position immediately.
"""
from __future__ import annotations

import asyncio
import logging
import re
import time
from dataclasses import dataclass
from typing import Awaitable, Callable

import httpx

from ..config import KolWatchdogConfig
from ..models import SocialPost

log = logging.getLogger("social.kol_watchdog")

SYNDICATION_URL = "https://cdn.syndication.twimg.com/tweet-result"
OEMBED_URL = "https://publish.twitter.com/oembed"
TWEET_ID_RE = re.compile(r"/status/(\d+)")

OnKolDelete = Callable[["KolWatch", str], Awaitable[None]]


@dataclass
class KolWatch:
    tweet_id: str
    handle: str
    url: str
    mint: str
    created_at: float
    status: str = "active"  # active | deleted | unavailable
    last_checked: float = 0.0


def extract_tweet_id(post: SocialPost) -> str | None:
    orig = post.raw.get("originalId") or post.raw.get("tweetId") or post.raw.get("tweet_id")
    if orig and str(orig).isdigit():
        return str(orig)
    if post.id and post.id.isdigit():
        return post.id
    if post.url:
        m = TWEET_ID_RE.search(post.url)
        if m:
            return m.group(1)
    return None


def is_delete_event(post: SocialPost) -> bool:
    if post.event.lower() in ("tweet_delete", "delete", "post_delete", "deleted"):
        return True
    if post.post_type.upper() in ("DELETE", "DELETED"):
        return True
    raw = post.raw or {}
    if raw.get("deleted") is True or raw.get("isDeleted") is True or raw.get("is_deleted") is True:
        return True
    if str(raw.get("status") or "").lower() in ("deleted", "tombstone", "unavailable"):
        return True
    return False


async def check_tweet_alive(client: httpx.AsyncClient, tweet_id: str, url: str = "") -> str:
    """Return 'alive', 'deleted', 'unavailable', or 'unknown' (transient error)."""
    # 1. X public syndication endpoint (fast, structured JSON with explicit TweetTombstone)
    if tweet_id.isdigit():
        try:
            resp = await client.get(
                SYNDICATION_URL,
                params={"id": tweet_id, "token": "0"},
                timeout=6.0,
            )
            if resp.status_code == 404:
                return "deleted"
            if resp.status_code == 200:
                if not resp.text.strip():
                    return "deleted"
                try:
                    data = resp.json()
                except ValueError:
                    data = {}
                typename = str(data.get("__typename") or "")
                if typename == "TweetTombstone" or data.get("tombstone"):
                    return "deleted"
                if data.get("id_str") or data.get("text"):
                    return "alive"
        except httpx.HTTPError as e:
            log.debug("syndication check failed for %s: %s", tweet_id, e)

    # 2. Fallback: X oEmbed endpoint
    target_url = url or (f"https://x.com/i/status/{tweet_id}" if tweet_id.isdigit() else "")
    if target_url:
        try:
            resp = await client.get(OEMBED_URL, params={"url": target_url}, timeout=6.0)
            if resp.status_code == 404:
                return "deleted"
            if resp.status_code == 403:
                return "unavailable"
            if resp.status_code == 200:
                return "alive"
        except httpx.HTTPError as e:
            log.debug("oembed check failed for %s: %s", tweet_id, e)

    return "unknown"


class KolWatchdog:
    def __init__(
        self,
        cfg: KolWatchdogConfig,
        client: httpx.AsyncClient,
        on_deleted: OnKolDelete,
    ):
        self.cfg = cfg
        self.client = client
        self.on_deleted = on_deleted
        # Keyed by (tweet_id, mint) so one tweet mentioning 2 CAs tracks both cleanly
        self._watches: dict[tuple[str, str], KolWatch] = {}

    def watch(self, mint: str, tweet_id: str, handle: str, url: str = "") -> KolWatch:
        key = (str(tweet_id), mint)
        existing = self._watches.get(key)
        if existing and existing.status == "active":
            return existing
        w = KolWatch(
            tweet_id=str(tweet_id),
            handle=handle.lstrip("@"),
            url=url or (f"https://x.com/{handle.lstrip('@')}/status/{tweet_id}" if handle else ""),
            mint=mint,
            created_at=time.time(),
        )
        self._watches[key] = w
        log.info("KOL WATCH armed: @%s tweet %s -> %s", w.handle, w.tweet_id, w.mint)
        return w

    def unwatch_mint(self, mint: str) -> None:
        for key in [k for k in self._watches if k[1] == mint]:
            del self._watches[key]

    def active_watches(self) -> list[KolWatch]:
        return [w for w in self._watches.values() if w.status == "active"]

    def watches_for_mint(self, mint: str) -> list[KolWatch]:
        return [w for w in self._watches.values() if w.mint == mint and w.status == "active"]

    async def handle_j7_post(self, post: SocialPost) -> list[KolWatch]:
        """Process an incoming J7 event. If it's a delete for a watched tweet, liquidate immediately."""
        if not self.cfg.enabled or not self.cfg.liquidate_on_delete:
            return []
        if not is_delete_event(post):
            return []
        tid = extract_tweet_id(post) or post.id
        triggered: list[KolWatch] = []
        for (watch_tid, _mint), w in list(self._watches.items()):
            if w.status != "active":
                continue
            if watch_tid == str(tid) or watch_tid == str(post.id):
                w.status = "deleted"
                w.last_checked = time.time()
                triggered.append(w)
                log.warning("🚨 KOL DELETE DETECTED (J7 live): @%s deleted tweet %s for %s!",
                            w.handle, w.tweet_id, w.mint)
                await self.on_deleted(w, f"KOL @{w.handle} deleted tweet {w.tweet_id} (live J7 event)")
        return triggered

    async def poll_once(self) -> list[KolWatch]:
        """Check all active watched tweets via X syndication/oEmbed."""
        if not self.cfg.enabled:
            return []
        active = self.active_watches()
        if not active:
            return []
        # Dedupe HTTP checks per tweet_id
        by_tid: dict[str, list[KolWatch]] = {}
        for w in active:
            by_tid.setdefault(w.tweet_id, []).append(w)

        triggered: list[KolWatch] = []
        for tid, group in by_tid.items():
            status = await check_tweet_alive(self.client, tid, group[0].url)
            now = time.time()
            for w in group:
                w.last_checked = now
            should_liq = (
                (status == "deleted" and self.cfg.liquidate_on_delete)
                or (status == "unavailable" and self.cfg.liquidate_on_unavailable)
            )
            if should_liq:
                for w in group:
                    if w.status != "active":
                        continue
                    w.status = status
                    triggered.append(w)
                    log.warning("🚨 KOL TWEET %s DETECTED (poller): @%s tweet %s for %s!",
                                status.upper(), w.handle, w.tweet_id, w.mint)
                    await self.on_deleted(
                        w,
                        f"KOL @{w.handle} tweet {w.tweet_id} is {status} (watchdog poll)",
                    )
        return triggered

    async def run(self, stop: asyncio.Event) -> None:
        while not stop.is_set():
            try:
                await self.poll_once()
            except Exception:
                log.exception("KOL watchdog poll failed")
            try:
                await asyncio.wait_for(stop.wait(), timeout=self.cfg.poll_interval_sec)
            except asyncio.TimeoutError:
                pass
