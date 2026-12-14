"""In-memory live feed store serving real mainnet tokens, whale trades, KOL posts, alerts, and SOL/USD to the dashboard."""
from __future__ import annotations

import time
from collections import deque
from typing import Any

from .config import Config
from .models import Evaluation, SocialPost, WalletBuy

MAX_ITEMS = 200


class LiveFeedStore:
    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self.sol_usd: float | None = None
        self._tokens: dict[str, dict[str, Any]] = {}
        self._token_order: deque[str] = deque(maxlen=MAX_ITEMS)
        self._posts: deque[dict[str, Any]] = deque(maxlen=MAX_ITEMS)
        self._trades: deque[dict[str, Any]] = deque(maxlen=MAX_ITEMS)
        self._alerts: deque[dict[str, Any]] = deque(maxlen=MAX_ITEMS)
        self._events: deque[tuple[int, dict[str, Any]]] = deque(maxlen=500)
        self._alert_seq = 0

    def _push_event(self, ev: dict[str, Any]) -> None:
        self._events.append((int(time.time() * 1000), ev))

    def record_evaluation(self, ev: Evaluation, source: str, *, status: str | None = None) -> None:
        p = ev.pair
        now_ms = int(time.time() * 1000)
        resolved_status = status or ("passed" if ev.passed else ("deferred" if ev.retryable else "rejected"))
        reasons = [f"{c.name}: {c.detail}" for c in ev.checks if not c.passed]
        reason = "; ".join(reasons[:2]) if reasons else None

        mint_revoked = next((c.passed for c in ev.checks if c.name == "mint_authority"), None)
        freeze_revoked = next((c.passed for c in ev.checks if c.name == "freeze_authority"), None)

        prev = self._tokens.get(ev.mint)
        series = list(prev["priceSeries"]) if prev else []
        if p and p.price_usd is not None:
            series.append(p.price_usd)
            series = series[-30:]

        token = {
            "mint": ev.mint,
            "symbol": p.symbol if p else ev.mint[:6],
            "name": p.name if p else ev.mint[:8],
            "status": resolved_status,
            "reason": reason,
            "source": source,
            "discoveredAt": prev["discoveredAt"] if prev else now_ms,
            "pairCreatedAt": int(p.created_at_ms) if (p and p.created_at_ms) else None,
            "priceUsd": p.price_usd if p else None,
            "priceChangeH1": p.price_change_h1 if p else None,
            "liquidityUsd": p.liquidity_usd if p else None,
            "volumeH1": p.volume_h1 if p else None,
            "marketCapUsd": (p.market_cap_usd or p.fdv_usd) if p else None,
            "buysH1": p.buys_h1 if p else None,
            "sellsH1": p.sells_h1 if p else None,
            "top10Pct": round(ev.top10_pct, 1) if ev.top10_pct is not None else None,
            "mintAuthorityRevoked": mint_revoked,
            "freezeAuthorityRevoked": freeze_revoked,
            "checks": [{"name": c.name, "passed": c.passed, "detail": c.detail} for c in ev.checks],
            "priceSeries": series,
            "holders": [],
            "trades": [],
        }
        self._tokens[ev.mint] = token
        if ev.mint in self._token_order:
            self._token_order.remove(ev.mint)
        self._token_order.appendleft(ev.mint)
        # Prune dict entries evicted from deque
        live_keys = set(self._token_order)
        for k in list(self._tokens.keys()):
            if k not in live_keys:
                self._tokens.pop(k, None)
        self._push_event({"type": "token", "payload": token})

    def record_wallet_buy(self, buy: WalletBuy, symbol: str = "") -> None:
        sol_usd_val = (buy.sol_spent * self.sol_usd) if self.sol_usd else 0.0
        total_usd = round(sol_usd_val + buy.stable_spent, 2) if (self.sol_usd or buy.stable_spent > 0) else None
        item = {
            "id": buy.signature,
            "wallet": buy.wallet,
            "label": buy.label,
            "side": "buy",
            "mint": buy.mint,
            "symbol": symbol or buy.mint[:6],
            "tokenAmount": buy.token_amount,
            "sol": buy.sol_spent,
            "usd": total_usd,
            "ts": int((buy.block_time or time.time()) * 1000),
            "signature": buy.signature,
        }
        self._trades.appendleft(item)
        self._push_event({"type": "trade", "payload": item})

    def record_social_post(self, post: SocialPost, matched_handle: bool, matched_keywords: list[str], cas: list[str]) -> None:
        ev_type = post.event if post.event in ("tweet", "tweet_update", "external_message") else "tweet"
        handle = post.handle or "unknown"
        item = {
            "id": post.id,
            "event": ev_type,
            "handle": handle,
            "displayName": handle,
            "text": post.text,
            "createdAt": int(time.time() * 1000),
            "url": post.url,
            "matchedHandle": matched_handle,
            "matchedKeywords": matched_keywords,
            "contractAddresses": cas,
        }
        self._posts.appendleft(item)
        self._push_event({"type": "post", "payload": item})

    def record_alert(self, kind: str, title: str, body: str, *, mint: str | None = None, delivered: bool = False) -> None:
        self._alert_seq += 1
        item: dict[str, Any] = {
            "id": f"al-{int(time.time() * 1000)}-{self._alert_seq}",
            "type": kind if kind in ("token", "whale", "social", "system") else "system",
            "title": title,
            "body": body,
            "ts": int(time.time() * 1000),
            "delivered": delivered,
        }
        if mint:
            item["mint"] = mint
        self._alerts.appendleft(item)
        self._push_event({"type": "alert", "payload": item})

    def snapshot(self) -> dict[str, Any]:
        c = self.cfg
        sources = [
            {
                "id": "dexscreener",
                "label": "DexScreener",
                "state": "online" if c.discovery.dexscreener.enabled else "offline",
                "detail": f"Polling every {c.discovery.dexscreener.poll_interval_sec}s",
            },
            {
                "id": "helius",
                "label": "Helius RPC / WS",
                "state": "online" if c.secrets.helius_api_key else "degraded",
                "detail": "Connected (Helius mainnet)" if c.secrets.helius_api_key else "Public Solana RPC",
            },
            {
                "id": "wallets",
                "label": "Whale Wallets",
                "state": "online" if c.wallets.tracked else "degraded",
                "detail": f"{len(c.wallets.tracked)} tracked wallet(s)",
            },
            {
                "id": "j7",
                "label": "J7Tracker KOLs",
                "state": "online" if c.secrets.j7_jwt else "offline",
                "detail": "Live stream" if c.secrets.j7_jwt else "No J7_JWT (X 5s poller active)",
            },
            {
                "id": "telegram",
                "label": "Telegram Alerts",
                "state": "online" if (c.secrets.telegram_bot_token and c.secrets.telegram_chat_id) else "offline",
                "detail": "Connected" if c.secrets.telegram_bot_token else "Not configured",
            },
        ]
        return {
            "tokens": [self._tokens[m] for m in self._token_order if m in self._tokens],
            "posts": list(self._posts),
            "trades": list(self._trades),
            "alerts": list(self._alerts),
            "solUsd": round(self.sol_usd, 2) if self.sol_usd is not None else None,
            "config": {
                "filters": {
                    "minLiquidityUsd": c.filters.min_liquidity_usd,
                    "maxTop10Pct": c.filters.max_top10_holders_pct,
                    "minAgeMin": c.filters.min_age_minutes,
                    "maxAgeMin": c.filters.max_age_minutes,
                    "minVolumeH1Usd": c.filters.min_volume_h1_usd,
                    "minTxnsH1": c.filters.min_txns_h1,
                    "requireMintRevoked": c.filters.require_mint_authority_revoked,
                    "requireFreezeRevoked": c.filters.require_freeze_authority_revoked,
                },
                "wallets": [{"address": w.address, "label": w.label} for w in c.wallets.tracked],
                "handles": list(c.social.filters.handles),
                "keywords": list(c.social.filters.keywords),
                "sources": sources,
            },
        }

    def events_since(self, since_ms: int) -> list[dict[str, Any]]:
        return [ev for ts, ev in self._events if ts > since_ms]
