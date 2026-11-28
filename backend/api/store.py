"""Storage for puzzles and clue reports.

Postgres when DATABASE_URL (or POSTGRES_URL) is set, as on Vercel with Neon;
otherwise a local SQLite file. Both use the same two tables.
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

    def save_puzzle(self, puzzle: Dict) -> None:
        with self._lock:
            self._db.execute(
                "INSERT OR IGNORE INTO puzzle (code, pack, seed, options, grid, created_at) VALUES (?,?,?,?,?,?)",
                (puzzle["code"], puzzle["pack"], puzzle["seed"], json.dumps(puzzle["options"]),
                 json.dumps(puzzle, ensure_ascii=False), time.time()),
            )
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

    def save_puzzle(self, puzzle: Dict) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO puzzle (code, pack, seed, options, grid, created_at) VALUES (%s,%s,%s,%s,%s,%s) "
                "ON CONFLICT (code) DO NOTHING",
                (puzzle["code"], puzzle["pack"], puzzle["seed"], json.dumps(puzzle["options"]),
                 json.dumps(puzzle, ensure_ascii=False), time.time()),
            )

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
