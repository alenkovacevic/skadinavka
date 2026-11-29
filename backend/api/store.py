"""Storage for puzzles and clue reports.

Postgres when DATABASE_URL (or POSTGRES_URL) is set, as on Vercel with Neon;
otherwise a local SQLite file. Both use the same tables:

* puzzle        every puzzle ever served (share links read it)
* report        clue reports
* ready_puzzle  the bank: generated puzzles nobody has been given yet, per
                pack and options key. A request takes (deletes) one row.
* live_hit      live generations per client (hashed IP), for the rate limit
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from pathlib import Path
from typing import Dict, List, Optional

SQLITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS puzzle (
    code        TEXT PRIMARY KEY,
    pack        TEXT NOT NULL,
    seed        INTEGER NOT NULL,
    options     TEXT NOT NULL,
    grid        TEXT NOT NULL,
    created_at  REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS report (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    puzzle_code TEXT NOT NULL,
    clue_id     TEXT NOT NULL,
    clue_key    TEXT NOT NULL,
    reason      TEXT NOT NULL,
    created_at  REAL NOT NULL,
    handled     INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS report_clue ON report (clue_key);
CREATE TABLE IF NOT EXISTS ready_puzzle (
    code        TEXT PRIMARY KEY,
    pack        TEXT NOT NULL,
    key         TEXT NOT NULL,
    created_at  REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS ready_key ON ready_puzzle (pack, key, created_at);
CREATE TABLE IF NOT EXISTS live_hit (
    ip          TEXT NOT NULL,
    created_at  REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS live_hit_ip ON live_hit (ip, created_at);
"""

POSTGRES_SCHEMA = [
    """CREATE TABLE IF NOT EXISTS puzzle (
        code        TEXT PRIMARY KEY,
        pack        TEXT NOT NULL,
        seed        BIGINT NOT NULL,
        options     TEXT NOT NULL,
        grid        TEXT NOT NULL,
        created_at  DOUBLE PRECISION NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS report (
        id          BIGSERIAL PRIMARY KEY,
        puzzle_code TEXT NOT NULL,
        clue_id     TEXT NOT NULL,
        clue_key    TEXT NOT NULL,
        reason      TEXT NOT NULL,
        created_at  DOUBLE PRECISION NOT NULL,
        handled     INTEGER NOT NULL DEFAULT 0
    )""",
    "CREATE INDEX IF NOT EXISTS report_clue ON report (clue_key)",
    """CREATE TABLE IF NOT EXISTS ready_puzzle (
        code        TEXT PRIMARY KEY,
        pack        TEXT NOT NULL,
        key         TEXT NOT NULL,
        created_at  DOUBLE PRECISION NOT NULL
    )""",
    "CREATE INDEX IF NOT EXISTS ready_key ON ready_puzzle (pack, key, created_at)",
    """CREATE TABLE IF NOT EXISTS live_hit (
        ip          TEXT NOT NULL,
        created_at  DOUBLE PRECISION NOT NULL
    )""",
    "CREATE INDEX IF NOT EXISTS live_hit_ip ON live_hit (ip, created_at)",
]


def database_url() -> Optional[str]:
    return os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL") or None


class Store:
    """SQLite store (local development and tests)."""

    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._db.executescript(SQLITE_SCHEMA)
            self._db.commit()

    def save_puzzle(self, puzzle: Dict, ready_key: Optional[str] = None) -> None:
        """Save a puzzle; with `ready_key`, also put it in the bank for that key."""
        now = time.time()
        with self._lock:
            self._db.execute(
                "INSERT OR IGNORE INTO puzzle (code, pack, seed, options, grid, created_at) VALUES (?,?,?,?,?,?)",
                (puzzle["code"], puzzle["pack"], puzzle["seed"], json.dumps(puzzle["options"]),
                 json.dumps(puzzle, ensure_ascii=False), now),
            )
            if ready_key is not None:
                self._db.execute(
                    "INSERT OR IGNORE INTO ready_puzzle (code, pack, key, created_at) VALUES (?,?,?,?)",
                    (puzzle["code"], puzzle["pack"], ready_key, now),
                )
            self._db.commit()

    def take_ready(self, pack: str, key: str) -> Optional[str]:
        """Remove the oldest banked puzzle for (pack, key) and return its code."""
        with self._lock:
            row = self._db.execute(
                "SELECT code FROM ready_puzzle WHERE pack = ? AND key = ? ORDER BY created_at LIMIT 1",
                (pack, key),
            ).fetchone()
            if row is None:
                return None
            self._db.execute("DELETE FROM ready_puzzle WHERE code = ?", (row["code"],))
            self._db.commit()
        return row["code"]

    def ready_counts(self, pack: str) -> Dict[str, int]:
        with self._lock:
            rows = self._db.execute(
                "SELECT key, COUNT(*) AS n FROM ready_puzzle WHERE pack = ? GROUP BY key", (pack,)
            ).fetchall()
        return {r["key"]: int(r["n"]) for r in rows}

    def hit_live(self, ip: str, limit: int, window: float) -> bool:
        """Record a live generation for `ip` unless it already has `limit` in the last `window` seconds."""
        now = time.time()
        with self._lock:
            row = self._db.execute(
                "SELECT COUNT(*) AS n FROM live_hit WHERE ip = ? AND created_at > ?", (ip, now - window)
            ).fetchone()
            if int(row["n"]) >= limit:
                return False
            self._db.execute("INSERT INTO live_hit (ip, created_at) VALUES (?,?)", (ip, now))
            self._db.commit()
        return True

    def prune(self, pack: str, live_before: float) -> None:
        """Drop banked puzzles of other packs and old rate-limit rows."""
        with self._lock:
            self._db.execute("DELETE FROM ready_puzzle WHERE pack <> ?", (pack,))
            self._db.execute("DELETE FROM live_hit WHERE created_at < ?", (live_before,))
            self._db.commit()

    def get_puzzle(self, code: str) -> Optional[Dict]:
        with self._lock:
            row = self._db.execute("SELECT grid FROM puzzle WHERE code = ?", (code,)).fetchone()
        return json.loads(row["grid"]) if row else None

    def add_report(self, code: str, clue_id: str, clue_key: str, reason: str) -> int:
        with self._lock:
            self._db.execute(
                "INSERT INTO report (puzzle_code, clue_id, clue_key, reason, created_at) VALUES (?,?,?,?,?)",
                (code, clue_id, clue_key, reason, time.time()),
            )
            self._db.commit()
            row = self._db.execute(
                "SELECT COUNT(*) AS n FROM report WHERE clue_key = ? AND handled = 0", (clue_key,)
            ).fetchone()
        return int(row["n"])

    def reported_clue_keys(self, threshold: int) -> List[str]:
        with self._lock:
            rows = self._db.execute(
                "SELECT clue_key FROM report WHERE handled = 0 GROUP BY clue_key HAVING COUNT(*) >= ?",
                (threshold,),
            ).fetchall()
        return [r["clue_key"] for r in rows]


class PostgresStore:
    """Postgres store (production). One short connection per call, which suits
    serverless instances and Neon's pooled endpoint."""

    def __init__(self, url: str) -> None:
        import psycopg  # only needed in production
        self._psycopg = psycopg
        self._url = url
        with self._connect() as conn:
            for stmt in POSTGRES_SCHEMA:
                conn.execute(stmt)

    def _connect(self):
        return self._psycopg.connect(self._url, autocommit=True, connect_timeout=10)

    def save_puzzle(self, puzzle: Dict, ready_key: Optional[str] = None) -> None:
        """Save a puzzle; with `ready_key`, also put it in the bank for that key."""
        now = time.time()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO puzzle (code, pack, seed, options, grid, created_at) VALUES (%s,%s,%s,%s,%s,%s) "
                "ON CONFLICT (code) DO NOTHING",
                (puzzle["code"], puzzle["pack"], puzzle["seed"], json.dumps(puzzle["options"]),
                 json.dumps(puzzle, ensure_ascii=False), now),
            )
            if ready_key is not None:
                conn.execute(
                    "INSERT INTO ready_puzzle (code, pack, key, created_at) VALUES (%s,%s,%s,%s) "
                    "ON CONFLICT (code) DO NOTHING",
                    (puzzle["code"], puzzle["pack"], ready_key, now),
                )

    def take_ready(self, pack: str, key: str) -> Optional[str]:
        """Remove the oldest banked puzzle for (pack, key) and return its code.
        SKIP LOCKED: two concurrent requests never get the same puzzle."""
        with self._connect() as conn:
            row = conn.execute(
                "DELETE FROM ready_puzzle WHERE code = ("
                "  SELECT code FROM ready_puzzle WHERE pack = %s AND key = %s"
                "  ORDER BY created_at LIMIT 1 FOR UPDATE SKIP LOCKED"
                ") RETURNING code",
                (pack, key),
            ).fetchone()
        return row[0] if row else None

    def ready_counts(self, pack: str) -> Dict[str, int]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT key, COUNT(*) FROM ready_puzzle WHERE pack = %s GROUP BY key", (pack,)
            ).fetchall()
        return {r[0]: int(r[1]) for r in rows}

    def hit_live(self, ip: str, limit: int, window: float) -> bool:
        """Record a live generation for `ip` unless it already has `limit` in the last `window` seconds.
        Not atomic: two simultaneous requests can both pass at the limit, which is fine here."""
        now = time.time()
        with self._connect() as conn:
            n = conn.execute(
                "SELECT COUNT(*) FROM live_hit WHERE ip = %s AND created_at > %s", (ip, now - window)
            ).fetchone()[0]
            if int(n) >= limit:
                return False
            conn.execute("INSERT INTO live_hit (ip, created_at) VALUES (%s,%s)", (ip, now))
        return True

    def prune(self, pack: str, live_before: float) -> None:
        """Drop banked puzzles of other packs and old rate-limit rows."""
        with self._connect() as conn:
            conn.execute("DELETE FROM ready_puzzle WHERE pack <> %s", (pack,))
            conn.execute("DELETE FROM live_hit WHERE created_at < %s", (live_before,))

    def get_puzzle(self, code: str) -> Optional[Dict]:
        with self._connect() as conn:
            row = conn.execute("SELECT grid FROM puzzle WHERE code = %s", (code,)).fetchone()
        return json.loads(row[0]) if row else None

    def add_report(self, code: str, clue_id: str, clue_key: str, reason: str) -> int:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO report (puzzle_code, clue_id, clue_key, reason, created_at) VALUES (%s,%s,%s,%s,%s)",
                (code, clue_id, clue_key, reason, time.time()),
            )
            row = conn.execute(
                "SELECT COUNT(*) FROM report WHERE clue_key = %s AND handled = 0", (clue_key,)
            ).fetchone()
        return int(row[0])

    def reported_clue_keys(self, threshold: int) -> List[str]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT clue_key FROM report WHERE handled = 0 GROUP BY clue_key HAVING COUNT(*) >= %s",
                (threshold,),
            ).fetchall()
        return [r[0] for r in rows]


def open_store(sqlite_path: Path):
    url = database_url()
    return PostgresStore(url) if url else Store(sqlite_path)
