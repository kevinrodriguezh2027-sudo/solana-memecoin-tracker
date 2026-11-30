"""J7Tracker Socket.IO feed: connect, authenticate with a JWT, stream posts, keep the JWT fresh."""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import time
from collections import OrderedDict
from typing import Any, Awaitable, Callable

import httpx
import socketio

from ..config import J7Config, load_secrets
from ..models import SocialPost

log = logging.getLogger("social.j7")

OnPost = Callable[[SocialPost, str], Awaitable[None]]
OnNotice = Callable[[str], Awaitable[None]]
TEXT_KEYS = ("text", "content", "full_text", "description")
TOKEN_KEYS = ("token", "jwt", "accessToken", "access_token", "sessionId")


def jwt_expiry(token: str) -> float | None:
    """The JWT's exp claim (unix seconds), without verifying the signature."""
    try:
        payload = token.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        exp = json.loads(base64.urlsafe_b64decode(payload)).get("exp")
        return float(exp) if exp else None
    except (IndexError, ValueError, AttributeError):
        return None


def collect_text(obj: Any, depth: int = 0) -> list[str]:
    """Every text-like field in a post, including quoted and replied-to posts."""
    if depth > 4:
        return []
    out: list[str] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in TEXT_KEYS and isinstance(v, str):
                out.append(v)
            elif isinstance(v, (dict, list)) and k not in ("media", "author", "user"):
                out += collect_text(v, depth + 1)
            elif k == "urls" and isinstance(v, list):
                out += [u for u in v if isinstance(u, str)]
    elif isinstance(obj, list):
        for v in obj[:20]:
            out += collect_text(v, depth + 1)
    return out


def parse_post(event: str, data: Any) -> SocialPost | None:
    if not isinstance(data, dict) or data.get("id") is None:
        return None
    author = data.get("author") or data.get("user") or {}
    handle = (author.get("handle") or author.get("username") or author.get("screen_name")
              or data.get("handle") or data.get("username") or "")
    text = next((data[k] for k in TEXT_KEYS if isinstance(data.get(k), str)), "")
    post_id = str(data.get("originalId") or data["id"])
    url = data.get("url") or data.get("tweetUrl") or ""
    if not url and handle and post_id.isdigit():
        url = f"https://x.com/{handle}/status/{post_id}"
    created = data.get("createdAt") or data.get("created_at") or data.get("time") or data.get("timestamp") or ""
    return SocialPost(
        id=str(data["id"]),
        event=event,
        handle=str(handle),
        text=text,
        url=url,
        created_at=str(created),
        post_type=str(data.get("type") or "TWEET"),
        raw=data,
    )


class J7Feed:
    def __init__(self, cfg: J7Config, jwt: str, env_file: str | None, on_post: OnPost, on_notice: OnNotice):
        self.cfg = cfg
        self.jwt = jwt
        self.env_file = env_file
        self.on_post = on_post
        self.on_notice = on_notice
        self._seen: OrderedDict[str, None] = OrderedDict()
        self._host_index = 0
        self._failures = 0
        self._expiry_warned = False
        self._reconnect = asyncio.Event()
        self.sio = socketio.AsyncClient(reconnection=False, logger=False, engineio_logger=False)
        self._register()

    # ---- dedupe ----
    def is_new(self, key: str) -> bool:
        if key in self._seen:
            self._seen.move_to_end(key)
            return False
        self._seen[key] = None
        while len(self._seen) > self.cfg.dedupe_cache_size:
            self._seen.popitem(last=False)
        return True

    # ---- socket events ----
    def _register(self) -> None:
        sio = self.sio

        @sio.event
        async def connect() -> None:
            self._failures = 0
            log.info("connected to %s, sending user_connected", self.host)
            await sio.emit("user_connected", self.jwt)

        @sio.event
        async def connect_error(data: Any) -> None:
            msg = data.get("message") if isinstance(data, dict) else str(data)
            log.warning("connect_error from %s: %s", self.host, msg)
            if msg in ("Invalid token", "Account disabled", "auth_error"):
                await self.refresh_jwt(force=True)

        @sio.event
        async def disconnect(reason: Any = None) -> None:
            log.warning("disconnected from %s (%s)", self.host, reason)
            self._reconnect.set()

        @sio.on("auth_error")
        async def auth_error(data: Any = None) -> None:
            log.warning("auth_error from J7: %s", data)
            if await self.refresh_jwt(force=True):
                self._reconnect.set()

        for event in self.cfg.events:
            sio.on(event, self._make_handler(event))

    def _make_handler(self, event: str) -> Callable[[Any], Awaitable[None]]:
        async def handler(data: Any = None) -> None:
            post = parse_post(event, data)
            if post is None:
                log.debug("ignored %s event without an id", event)
                return
            search = "\n".join(collect_text(data))
            try:
                await self.on_post(post, search)
            except Exception:
                log.exception("handling %s %s failed", event, post.id)
        return handler

    @property
    def host(self) -> str:
        return self.cfg.hosts[self._host_index % len(self.cfg.hosts)]

    # ---- JWT refresh ----
    def seconds_left(self) -> float | None:
        exp = jwt_expiry(self.jwt)
        return exp - time.time() if exp else None

    async def refresh_jwt(self, force: bool = False) -> bool:
        """Try J7's refresh endpoint, then a changed J7_JWT in .env. Returns True when the JWT changed."""
        left = self.seconds_left()
        if not force and left is not None and left > self.cfg.refresh_before_expiry_min * 60:
            return False
        old = self.jwt
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.post(
                    self.cfg.refresh_url,
                    json={},
                    headers={"Origin": self.cfg.origin, "X-J7-Auth": "1", "Authorization": f"Bearer {self.jwt}"},
                )
            body = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
            if resp.status_code == 200:
                new = next((body[k] for k in TOKEN_KEYS if isinstance(body.get(k), str) and body[k]), None)
                if new and new != old:
                    self.jwt = new
                    log.info("J7 JWT refreshed via API (expires in %s)", _fmt_left(self.seconds_left()))
                else:
                    log.info("J7 session extended via API (expiresAt=%s)", body.get("expiresAt"))
            else:
                log.warning("J7 refresh endpoint returned %s: %s", resp.status_code, body.get("reason") or resp.text[:120])
        except (httpx.HTTPError, ValueError) as e:
            log.warning("J7 refresh request failed: %s", e)

        if self.jwt == old:
            env_jwt = load_secrets(self.env_file, override=True).j7_jwt
            if env_jwt and env_jwt != old:
                self.jwt = env_jwt
                log.info("picked up new J7_JWT from %s (expires in %s)", self.env_file, _fmt_left(self.seconds_left()))

        if self.jwt != old:
            self._expiry_warned = False
            return True
        left = self.seconds_left()
        if left is not None and left < self.cfg.refresh_before_expiry_min * 60 and not self._expiry_warned:
            self._expiry_warned = True
            await self.on_notice(
                f"⚠️ J7Tracker JWT expires in {_fmt_left(left)} and could not be refreshed automatically. "
                f"Paste a fresh token into J7_JWT in .env; the bot reloads it without a restart."
            )
        return False

    async def _refresh_loop(self, stop: asyncio.Event) -> None:
        while not stop.is_set():
            if await self.refresh_jwt():
                self._reconnect.set()
            try:
                await asyncio.wait_for(stop.wait(), timeout=300)
            except asyncio.TimeoutError:
                pass

    # ---- main loop ----
    async def run(self, stop: asyncio.Event) -> None:
        if not self.jwt:
            log.warning("J7 feed is enabled but J7_JWT is not set, skipping it")
            return
        left = self.seconds_left()
        log.info("J7 JWT %s", f"expires in {_fmt_left(left)}" if left is not None else "has no exp claim")
        refresher = asyncio.create_task(self._refresh_loop(stop))
        backoff = 1.0
        try:
            while not stop.is_set():
                self._reconnect.clear()
                try:
                    await self.sio.connect(
                        f"{self.host}?rows=1",
                        transports=["websocket"],
                        headers={"Origin": self.cfg.origin, "Authorization": f"Bearer {self.jwt}"},
                        auth={"token": self.jwt},
                        wait_timeout=10,
                    )
                    backoff = 1.0
                    stop_wait = asyncio.create_task(stop.wait())
                    reconnect_wait = asyncio.create_task(self._reconnect.wait())
                    await asyncio.wait({stop_wait, reconnect_wait}, return_when=asyncio.FIRST_COMPLETED)
                    stop_wait.cancel()
                    reconnect_wait.cancel()
                except socketio.exceptions.ConnectionError as e:
                    self._failures += 1
                    log.warning("could not connect to %s: %s", self.host, e)
                    if self._failures >= 3 and len(self.cfg.hosts) > 1:
                        self._host_index += 1
                        self._failures = 0
                        log.info("failing over to %s", self.host)
                finally:
                    if self.sio.connected:
                        await self.sio.disconnect()
                if not stop.is_set():
                    try:
                        await asyncio.wait_for(stop.wait(), timeout=backoff)
                    except asyncio.TimeoutError:
                        pass
                    backoff = min(backoff * 2, 60)
        finally:
            refresher.cancel()


def _fmt_left(seconds: float | None) -> str:
    if seconds is None:
        return "?"
    if seconds <= 0:
        return "0m (expired)"
    h, m = divmod(int(seconds) // 60, 60)
    return f"{h}h{m:02d}m" if h else f"{m}m"
