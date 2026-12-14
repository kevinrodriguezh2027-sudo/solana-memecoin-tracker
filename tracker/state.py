from __future__ import annotations

import sqlite3
import time
from pathlib import Path


class State:
    """SQLite store so restarts don't re-alert on tokens, wallet swaps or posts already handled."""

    def __init__(self, path: str):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path)
        self._db.executescript(
            """
            CREATE TABLE IF NOT EXISTS tokens (
                mint TEXT PRIMARY KEY,
                status TEXT NOT NULL,
                reason TEXT,
                source TEXT,
                checks INTEGER NOT NULL DEFAULT 0,
                first_seen REAL NOT NULL,
                last_checked REAL
            );
            CREATE TABLE IF NOT EXISTS seen (
                kind TEXT NOT NULL,
                key TEXT NOT NULL,
                ts REAL NOT NULL,
                PRIMARY KEY (kind, key)
            );
            CREATE TABLE IF NOT EXISTS positions (
                mint TEXT PRIMARY KEY,
                symbol TEXT NOT NULL,
                strategy TEXT NOT NULL,
                mode TEXT NOT NULL,
                status TEXT NOT NULL,
                alpha_score REAL NOT NULL,
                entry_sol REAL NOT NULL,
                remaining_cost_sol REAL NOT NULL,
                realized_sol REAL NOT NULL DEFAULT 0,
                token_amount REAL NOT NULL,
                initial_token_amount REAL NOT NULL,
                entry_price_usd REAL NOT NULL,
                current_price_usd REAL NOT NULL,
                peak_price_usd REAL NOT NULL,
                entry_liquidity_usd REAL NOT NULL,
                tp1_hit INTEGER NOT NULL DEFAULT 0,
                tp2_hit INTEGER NOT NULL DEFAULT 0,
                opened_at REAL NOT NULL,
                closed_at REAL,
                close_reason TEXT,
                kol_handle TEXT,
                kol_tweet_id TEXT,
                kol_url TEXT
            );
            CREATE TABLE IF NOT EXISTS trades (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                mint TEXT NOT NULL,
                symbol TEXT NOT NULL,
                side TEXT NOT NULL,
                mode TEXT NOT NULL,
                strategy TEXT NOT NULL,
                sol_amount REAL NOT NULL,
                token_amount REAL NOT NULL,
                price_usd REAL,
                pnl_sol REAL,
                pnl_pct REAL,
                reason TEXT NOT NULL,
                tx_sig TEXT,
                ts REAL NOT NULL
            );
            """
        )
        self._db.row_factory = sqlite3.Row
        self._db.commit()

    def token_status(self, mint: str) -> tuple[str, int] | None:
        row = self._db.execute("SELECT status, checks FROM tokens WHERE mint = ?", (mint,)).fetchone()
        return (row[0], row[1]) if row else None

    def record_token(self, mint: str, status: str, reason: str, source: str) -> None:
        now = time.time()
        self._db.execute(
            """
            INSERT INTO tokens (mint, status, reason, source, checks, first_seen, last_checked)
            VALUES (?, ?, ?, ?, 1, ?, ?)
            ON CONFLICT(mint) DO UPDATE SET
                status = excluded.status, reason = excluded.reason,
                checks = tokens.checks + 1, last_checked = excluded.last_checked
            """,
            (mint, status, reason, source, now, now),
        )
        self._db.commit()

    def mark_seen(self, kind: str, key: str) -> bool:
        """Return True the first time a (kind, key) pair is seen."""
        cur = self._db.execute("INSERT OR IGNORE INTO seen (kind, key, ts) VALUES (?, ?, ?)", (kind, key, time.time()))
        self._db.commit()
        return cur.rowcount == 1

    def is_seen(self, kind: str, key: str) -> bool:
        return self._db.execute("SELECT 1 FROM seen WHERE kind = ? AND key = ?", (kind, key)).fetchone() is not None

    # ---- trading persistence ----
    def upsert_position(self, row: dict) -> None:
        self._db.execute(
            """
            INSERT INTO positions (
                mint, symbol, strategy, mode, status, alpha_score,
                entry_sol, remaining_cost_sol, realized_sol,
                token_amount, initial_token_amount,
                entry_price_usd, current_price_usd, peak_price_usd, entry_liquidity_usd,
                tp1_hit, tp2_hit, opened_at, closed_at, close_reason,
                kol_handle, kol_tweet_id, kol_url
            ) VALUES (
                :mint, :symbol, :strategy, :mode, :status, :alpha_score,
                :entry_sol, :remaining_cost_sol, :realized_sol,
                :token_amount, :initial_token_amount,
                :entry_price_usd, :current_price_usd, :peak_price_usd, :entry_liquidity_usd,
                :tp1_hit, :tp2_hit, :opened_at, :closed_at, :close_reason,
                :kol_handle, :kol_tweet_id, :kol_url
            )
            ON CONFLICT(mint) DO UPDATE SET
                symbol = excluded.symbol,
                strategy = excluded.strategy,
                mode = excluded.mode,
                status = excluded.status,
                alpha_score = excluded.alpha_score,
                entry_sol = excluded.entry_sol,
                remaining_cost_sol = excluded.remaining_cost_sol,
                realized_sol = excluded.realized_sol,
                token_amount = excluded.token_amount,
                initial_token_amount = excluded.initial_token_amount,
                entry_price_usd = excluded.entry_price_usd,
                current_price_usd = excluded.current_price_usd,
                peak_price_usd = excluded.peak_price_usd,
                entry_liquidity_usd = excluded.entry_liquidity_usd,
                tp1_hit = excluded.tp1_hit,
                tp2_hit = excluded.tp2_hit,
                opened_at = excluded.opened_at,
                closed_at = excluded.closed_at,
                close_reason = excluded.close_reason,
                kol_handle = excluded.kol_handle,
                kol_tweet_id = excluded.kol_tweet_id,
                kol_url = excluded.kol_url
            """,
            row,
        )
        self._db.commit()

    def load_positions(self, status: str | None = None) -> list[dict]:
        if status:
            rows = self._db.execute("SELECT * FROM positions WHERE status = ? ORDER BY opened_at DESC", (status,)).fetchall()
        else:
            rows = self._db.execute("SELECT * FROM positions ORDER BY opened_at DESC").fetchall()
        return [dict(r) for r in rows]

    def record_trade(self, row: dict) -> None:
        self._db.execute(
            """
            INSERT INTO trades (
                mint, symbol, side, mode, strategy, sol_amount, token_amount,
                price_usd, pnl_sol, pnl_pct, reason, tx_sig, ts
            ) VALUES (
                :mint, :symbol, :side, :mode, :strategy, :sol_amount, :token_amount,
                :price_usd, :pnl_sol, :pnl_pct, :reason, :tx_sig, :ts
            )
            """,
            row,
        )
        self._db.commit()

    def list_trades(self, limit: int = 100) -> list[dict]:
        rows = self._db.execute("SELECT * FROM trades ORDER BY ts DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def close(self) -> None:
        self._db.close()
