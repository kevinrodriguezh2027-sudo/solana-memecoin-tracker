from __future__ import annotations

import asyncio
import logging

from telegram import Bot
from telegram.constants import ParseMode
from telegram.error import RetryAfter, TelegramError

log = logging.getLogger("alerts")


class Alerter:
    """Queues alerts and sends them to Telegram at a steady pace. Always logs them too."""

    def __init__(self, token: str, chat_id: str, enabled: bool = True, min_interval: float = 1.0):
        self.enabled = enabled and bool(token and chat_id)
        if enabled and not self.enabled:
            log.warning("Telegram not configured (TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID), alerts go to the log only")
        self._bot = Bot(token) if self.enabled else None
        self._chat_id = chat_id
        self._min_interval = min_interval
        self._queue: asyncio.Queue[str] = asyncio.Queue()

    async def send(self, text: str) -> None:
        log.info("ALERT\n%s", text)
        if self.enabled:
            await self._queue.put(text)

    async def send_now(self, text: str) -> None:
        """Send immediately and raise on failure. Used by --test-telegram."""
        if not self._bot:
            raise RuntimeError("Telegram is not configured")
        await self._bot.send_message(self._chat_id, text, parse_mode=ParseMode.HTML, disable_web_page_preview=True)

    async def run(self, stop: asyncio.Event) -> None:
        if not self._bot:
            return
        while not stop.is_set() or not self._queue.empty():
            try:
                text = await asyncio.wait_for(self._queue.get(), timeout=1)
            except asyncio.TimeoutError:
                continue
            for _ in range(3):
                try:
                    await self.send_now(text)
                    break
                except RetryAfter as e:
                    wait = float(getattr(e.retry_after, "total_seconds", lambda: e.retry_after)())
                    log.warning("Telegram rate limit, waiting %.0fs", wait)
                    await asyncio.sleep(wait)
                except TelegramError as e:
                    log.error("Telegram send failed: %s", e)
                    break
            await asyncio.sleep(self._min_interval)
