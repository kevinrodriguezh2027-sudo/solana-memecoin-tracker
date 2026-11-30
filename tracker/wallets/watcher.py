from __future__ import annotations

import asyncio
import logging
from typing import Awaitable, Callable

from ..config import TrackedWallet, WalletsConfig
from ..models import WalletBuy
from ..rpc import RpcError, SolanaRpc
from ..state import State
from .parser import parse_buys

log = logging.getLogger("wallets")

OnBuy = Callable[[WalletBuy], Awaitable[None]]


class WalletWatcher:
    """Polls each tracked wallet's recent signatures and reports new buys."""

    def __init__(self, cfg: WalletsConfig, rpc: SolanaRpc, state: State, on_buy: OnBuy):
        self.cfg = cfg
        self.rpc = rpc
        self.state = state
        self.on_buy = on_buy

    async def handle_tx(self, tx: dict, wallet: TrackedWallet) -> None:
        for buy in parse_buys(tx, wallet.address, wallet.label):
            if buy.sol_spent < self.cfg.min_buy_sol and buy.stable_spent <= 0:
                log.info("skip %s buy of %s: %.3f SOL < min %.3f", wallet.label or wallet.address,
                         buy.mint, buy.sol_spent, self.cfg.min_buy_sol)
                continue
            if not self.state.mark_seen("buy", f"{buy.signature}:{buy.mint}"):
                continue
            log.info("BUY %s bought %s for %.3f SOL / $%.2f stable (tx %s)", wallet.label or wallet.address,
                     buy.mint, buy.sol_spent, buy.stable_spent, buy.signature)
            await self.on_buy(buy)

    async def _poll_wallet(self, wallet: TrackedWallet) -> None:
        sigs = await self.rpc.get_signatures(wallet.address, limit=20)
        primed = self.state.mark_seen("wallet_primed", wallet.address)
        new = [s for s in sigs if s.get("err") is None and not self.state.is_seen("sig", s["signature"])]
        for s in reversed(new):  # oldest first
            self.state.mark_seen("sig", s["signature"])
            if primed:
                continue  # first run: remember history without alerting on it
            tx = await self.rpc.get_transaction(s["signature"])
            if tx:
                await self.handle_tx(tx, wallet)
        if primed:
            log.info("primed %s with %d recent txs (no alerts for history)", wallet.label or wallet.address, len(new))

    async def run(self, stop: asyncio.Event) -> None:
        if not self.cfg.tracked:
            log.info("no tracked wallets configured, wallet watcher idle")
            return
        log.info("watching %d wallet(s) every %ss", len(self.cfg.tracked), self.cfg.poll_interval_sec)
        while not stop.is_set():
            for wallet in self.cfg.tracked:
                try:
                    await self._poll_wallet(wallet)
                except RpcError as e:
                    log.warning("poll %s failed: %s", wallet.label or wallet.address, e)
                except Exception:
                    log.exception("poll %s crashed", wallet.label or wallet.address)
            try:
                await asyncio.wait_for(stop.wait(), timeout=self.cfg.poll_interval_sec)
            except asyncio.TimeoutError:
                pass
