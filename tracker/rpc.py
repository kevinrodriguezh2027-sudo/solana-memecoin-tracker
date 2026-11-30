from __future__ import annotations

import itertools
from typing import Any

import httpx

from .http import HttpError, request_json


class RpcError(RuntimeError):
    pass


class SolanaRpc:
    """Minimal async JSON-RPC client for the read-only calls the tracker needs."""

    def __init__(self, client: httpx.AsyncClient, url: str):
        self._client = client
        self._url = url
        self._ids = itertools.count(1)

    async def call(self, method: str, params: list[Any]) -> Any:
        body = {"jsonrpc": "2.0", "id": next(self._ids), "method": method, "params": params}
        try:
            data = await request_json(self._client, "POST", self._url, json=body)
        except HttpError as e:
            raise RpcError(f"{method}: {e}") from e
        if "error" in data:
            err = data["error"]
            raise RpcError(f"{method}: {err.get('code')} {err.get('message')}")
        return data.get("result")

    async def get_parsed_account(self, address: str) -> dict[str, Any] | None:
        res = await self.call("getAccountInfo", [address, {"encoding": "jsonParsed", "commitment": "confirmed"}])
        return (res or {}).get("value")

    async def get_multiple_parsed_accounts(self, addresses: list[str]) -> list[dict[str, Any] | None]:
        out: list[dict[str, Any] | None] = []
        for i in range(0, len(addresses), 100):
            chunk = addresses[i : i + 100]
            res = await self.call("getMultipleAccounts", [chunk, {"encoding": "jsonParsed", "commitment": "confirmed"}])
            out.extend((res or {}).get("value") or [None] * len(chunk))
        return out

    async def get_token_largest_accounts(self, mint: str) -> list[dict[str, Any]]:
        res = await self.call("getTokenLargestAccounts", [mint, {"commitment": "confirmed"}])
        return (res or {}).get("value") or []

    async def get_signatures(self, address: str, limit: int = 20) -> list[dict[str, Any]]:
        return await self.call("getSignaturesForAddress", [address, {"limit": limit, "commitment": "confirmed"}]) or []

    async def get_transaction(self, signature: str) -> dict[str, Any] | None:
        return await self.call(
            "getTransaction",
            [signature, {"encoding": "jsonParsed", "maxSupportedTransactionVersion": 0, "commitment": "confirmed"}],
        )
