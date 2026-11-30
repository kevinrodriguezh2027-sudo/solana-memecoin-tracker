from __future__ import annotations

from ..models import MintInfo
from ..rpc import RpcError, SolanaRpc


def parse_mint_account(account: dict | None) -> MintInfo:
    if not account:
        raise RpcError("mint account not found")
    data = account.get("data") or {}
    parsed = data.get("parsed") if isinstance(data, dict) else None
    if not parsed or parsed.get("type") != "mint":
        raise RpcError("account is not a token mint")
    info = parsed["info"]
    decimals = int(info.get("decimals") or 0)
    return MintInfo(
        program=data.get("program", ""),
        decimals=decimals,
        supply=int(info.get("supply") or 0) / 10**decimals,
        mint_authority=info.get("mintAuthority"),
        freeze_authority=info.get("freezeAuthority"),
        extensions=[e.get("extension", "") for e in info.get("extensions") or []],
    )


async def fetch_mint(rpc: SolanaRpc, mint: str) -> MintInfo:
    return parse_mint_account(await rpc.get_parsed_account(mint))


async def fetch_holders(rpc: SolanaRpc, mint: str) -> list[tuple[str, str | None, float]]:
    """Largest token accounts (up to 20) with their owner wallet."""
    largest = await rpc.get_token_largest_accounts(mint)
    addresses = [a["address"] for a in largest]
    accounts = await rpc.get_multiple_parsed_accounts(addresses) if addresses else []
    out = []
    for entry, acct in zip(largest, accounts):
        owner = None
        try:
            owner = acct["data"]["parsed"]["info"]["owner"]
        except (TypeError, KeyError):
            pass
        out.append((entry["address"], owner, float(entry.get("uiAmount") or 0)))
    return out
