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
            """
        )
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

    def close(self) -> None:
        self._db.close()
