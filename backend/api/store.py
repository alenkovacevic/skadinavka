"""SQLite storage for puzzles and clue reports (Postgres in production, per the spec)."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Dict, List, Optional

SCHEMA = """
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


class Store:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._db.executescript(SCHEMA)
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
