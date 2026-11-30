from __future__ import annotations

import asyncio
import logging
import random
from typing import Any

import httpx

log = logging.getLogger("http")

RETRY_STATUS = {429, 500, 502, 503, 504}


class HttpError(RuntimeError):
    pass


async def request_json(
    client: httpx.AsyncClient,
    method: str,
    url: str,
    *,
    retries: int = 4,
    **kwargs: Any,
) -> Any:
    """Send a request and decode JSON, backing off on rate limits and server errors."""
    delay = 1.0
    for attempt in range(retries + 1):
        try:
            resp = await client.request(method, url, **kwargs)
        except (httpx.TransportError, httpx.TimeoutException) as e:
            if attempt == retries:
                raise HttpError(f"{method} {_redact(url)} failed: {e}") from e
            log.debug("network error on %s (%s), retrying in %.1fs", _redact(url), e, delay)
        else:
            if resp.status_code not in RETRY_STATUS:
                if resp.status_code >= 400:
                    raise HttpError(f"{method} {_redact(url)} -> HTTP {resp.status_code}: {resp.text[:200]}")
                return resp.json()
            if attempt == retries:
                raise HttpError(f"{method} {_redact(url)} -> HTTP {resp.status_code} after {retries} retries")
            retry_after = resp.headers.get("retry-after")
            if retry_after and retry_after.isdigit():
                delay = max(delay, float(retry_after))
            log.debug("HTTP %s on %s, retrying in %.1fs", resp.status_code, _redact(url), delay)
        await asyncio.sleep(delay + random.uniform(0, 0.5))
        delay = min(delay * 2, 30)
    raise AssertionError("unreachable")


def _redact(url: str) -> str:
    return url.split("api-key=")[0] + ("api-key=***" if "api-key=" in url else "")
