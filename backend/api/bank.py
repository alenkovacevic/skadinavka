"""Bank of ready puzzles in the database, for serverless hosting (Vercel).

A serverless function cannot keep worker processes or in-memory queues between
requests, so the ready pool lives in the `ready_puzzle` table instead:

* POST /api/puzzles takes (deletes) one banked puzzle for its options key and
  only builds a puzzle live when the bank for that key is empty.
* A scheduled call to POST /api/internal/refill tops every key back up to
  `per_key`, inside a time budget.
* `python -m api.bank` does the same from any machine with DATABASE_URL set,
  with several worker processes. Use it for the first fill and after a new pack.

Puzzles depend only on pack + seed + options, so where they are built does
not matter.
"""
from __future__ import annotations

import argparse
import logging
import os
import secrets
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict
from pathlib import Path
from typing import Dict, List, Optional

from skandi.generator import DIFFICULTIES, SIZES, GenerationError, Options
from skandi.pack import Pack, latest_pack_version, load_pack_version
from skandi.puzzle import build_puzzle

from .store import open_store

log = logging.getLogger("skandi.bank")

LIVE_WINDOW = 3600.0  # seconds; rate-limit rows older than this are pruned
# Complete fills compared per banked puzzle (live generation compares 2). Nobody waits
# for the bank, so it can spend more time on more on-topic grids.
BANK_FILLS = int(os.environ.get("SKANDI_BANK_FILLS", "4"))


def bank_key(opts: Options) -> str:
    return f"{opts.topic or ''}|{opts.size}|{opts.difficulty}|{int(opts.solution)}"


def all_options(pack: Pack) -> List[Options]:
    """Every option combination the web app can ask for, most requested first
    (the app's defaults are medium size, medium difficulty, with solution)."""
    sizes = sorted(SIZES, key=lambda s: s != "medium")
    diffs = sorted(DIFFICULTIES, key=lambda d: d != "medium")
    topics: List[Optional[str]] = [None] + [t.slug for t in pack.choosable]
    return [Options(size=s, topic=t, difficulty=d, solution=sol)
            for sol in (True, False) for s in sizes for d in diffs for t in topics]


def plan(pack: Pack, counts: Dict[str, int], per_key: int,
         options: Optional[List[Options]] = None) -> List[Options]:
    """Puzzles to build so that every key has `per_key`, breadth first:
    every key gets its next puzzle before any key gets two more."""
    options = all_options(pack) if options is None else options
    todo: List[Options] = []
    for level in range(1, per_key + 1):
        todo += [o for o in options if counts.get(bank_key(o), 0) < level]
    return todo


def _build(pack_version: str, opts: Dict, seed: int, fills: Optional[int] = None) -> Dict:
    """Runs in a worker process (CLI)."""
    return build_puzzle(load_pack_version(pack_version), Options(**opts), seed, fills=fills)


def refill(store, pack: Pack, per_key: int, budget: float,
           options: Optional[List[Options]] = None, fills: int = BANK_FILLS) -> Dict:
    """Top the bank up inside the request, one puzzle at a time, until every key
    has `per_key` or `budget` seconds have passed. Safe to run concurrently:
    two runs only overfill a key slightly."""
    t0 = time.monotonic()
    store.prune(pack.version, time.time() - LIVE_WINDOW)
    todo = plan(pack, store.ready_counts(pack.version), per_key, options)
    built = failed = 0
    for opts in todo:
        if time.monotonic() - t0 >= budget:
            break
        try:
            puzzle = build_puzzle(pack, opts, secrets.randbelow(2**31), fills=fills)
        except GenerationError as e:
            failed += 1
            log.warning("bank: no fill for %s: %s", bank_key(opts), e)
            continue
        store.save_puzzle(puzzle, ready_key=bank_key(opts))
        built += 1
    return {"pack": pack.version, "built": built, "failed": failed,
            "missing": len(todo) - built - failed, "seconds": round(time.monotonic() - t0, 1)}


def refill_parallel(store, pack: Pack, per_key: int, workers: int, fills: int = BANK_FILLS) -> Dict:
    """CLI version: build the whole plan in worker processes, save in this one."""
    t0 = time.monotonic()
    store.prune(pack.version, time.time() - LIVE_WINDOW)
    todo = plan(pack, store.ready_counts(pack.version), per_key)
    built = failed = 0
    with ProcessPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(_build, pack.version, asdict(o), secrets.randbelow(2**31), fills): o for o in todo}
        for i, fut in enumerate(as_completed(futs), 1):
            opts = futs[fut]
            try:
                store.save_puzzle(fut.result(), ready_key=bank_key(opts))
                built += 1
            except GenerationError as e:
                failed += 1
                log.warning("bank: no fill for %s: %s", bank_key(opts), e)
            if i % 25 == 0 or i == len(todo):
                log.info("bank: %d/%d built, %d failed", built, len(todo), failed)
    return {"pack": pack.version, "built": built, "failed": failed,
            "missing": len(todo) - built - failed, "seconds": round(time.monotonic() - t0, 1)}


def main() -> None:
    ap = argparse.ArgumentParser(description="Fill the ready-puzzle bank (DATABASE_URL, else local SQLite).")
    ap.add_argument("--per-key", type=int, default=int(os.environ.get("SKANDI_BANK_PER_KEY", "8")))
    ap.add_argument("--workers", type=int, default=os.cpu_count() or 2)
    ap.add_argument("--pack", default=os.environ.get("SKANDI_PACK") or latest_pack_version("bs"))
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    root = Path(__file__).resolve().parents[2]
    store = open_store(Path(os.environ.get("SKANDI_DB") or root / "var" / "skandi.db"))
    pack = load_pack_version(args.pack)
    print(refill_parallel(store, pack, args.per_key, args.workers))


if __name__ == "__main__":
    main()
