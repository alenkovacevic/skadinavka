"""Pool of ready puzzles per (topic, size, difficulty, solution), refilled in the background.

Generation is CPU-bound, so it runs in worker processes. Live requests get their
own executor so they never queue behind pool refills.
"""
from __future__ import annotations

import logging
import secrets
import threading
import uuid
from collections import deque
from concurrent.futures import Future, ProcessPoolExecutor
from dataclasses import asdict
from typing import Deque, Dict, Optional, Tuple

from skandi.generator import Options
from skandi.pack import load_pack_version
from skandi.puzzle import build_puzzle

from .store import Store

log = logging.getLogger("skandi.pool")

Key = Tuple[str, str, str, bool]  # topic ("" = general), size, difficulty, solution


def _generate(pack_version: str, opts: Dict, seed: int) -> Dict:
    """Runs in a worker process."""
    return build_puzzle(load_pack_version(pack_version), Options(**opts), seed)


def key_of(opts: Options) -> Key:
    return (opts.topic or "", opts.size, opts.difficulty, opts.solution)


class PuzzlePool:
    def __init__(self, store: Store, pack_version: str, target: int = 3,
                 live_workers: int = 2, refill_workers: int = 1) -> None:
        self.store = store
        self.pack_version = pack_version
        self.target = target
        self._live = ProcessPoolExecutor(max_workers=live_workers)
        self._refill = ProcessPoolExecutor(max_workers=refill_workers)
        self._ready: Dict[Key, Deque[str]] = {}
        self._refilling: Dict[Key, int] = {}
        self._jobs: Dict[str, Future] = {}
        self._lock = threading.Lock()

    # -- requests -------------------------------------------------------
    def take(self, opts: Options) -> Optional[str]:
        """A ready puzzle code from the pool, or None. Triggers a refill either way."""
        key = key_of(opts)
        with self._lock:
            q = self._ready.get(key)
            code = q.popleft() if q else None
        self.refill(opts)
        return code

    def start_job(self, opts: Options) -> str:
        job_id = uuid.uuid4().hex[:12]
        fut = self._live.submit(_generate, self.pack_version, asdict(opts), secrets.randbelow(2**31))
        fut.add_done_callback(self._save_result)
        with self._lock:
            self._jobs[job_id] = fut
        return job_id

    def job(self, job_id: str) -> Optional[Dict]:
        with self._lock:
            fut = self._jobs.get(job_id)
        if fut is None:
            return None
        if not fut.done():
            return {"status": "pending"}
        if fut.exception() is not None:
            return {"status": "failed", "error": str(fut.exception())}
        return {"status": "ready", "code": fut.result()["code"]}

    # -- background refill ----------------------------------------------
    def refill(self, opts: Options) -> None:
        key = key_of(opts)
        with self._lock:
            have = len(self._ready.get(key, ())) + self._refilling.get(key, 0)
            missing = max(0, self.target - have)
            self._refilling[key] = self._refilling.get(key, 0) + missing
        for _ in range(missing):
            fut = self._refill.submit(_generate, self.pack_version, asdict(opts), secrets.randbelow(2**31))
            fut.add_done_callback(lambda f, key=key: self._pool_result(key, f))

    def warm(self, keys) -> None:
        for opts in keys:
            self.refill(opts)

    def _save_result(self, fut: Future) -> None:
        if fut.exception() is None:
            self.store.save_puzzle(fut.result())
        else:
            log.error("generation failed: %s", fut.exception())

    def _pool_result(self, key: Key, fut: Future) -> None:
        with self._lock:
            self._refilling[key] = max(0, self._refilling.get(key, 0) - 1)
        if fut.exception() is not None:
            log.error("pool generation failed for %s: %s", key, fut.exception())
            return
        puzzle = fut.result()
        self.store.save_puzzle(puzzle)
        with self._lock:
            self._ready.setdefault(key, deque()).append(puzzle["code"])

    def stats(self) -> Dict:
        with self._lock:
            return {
                "ready": {"|".join(map(str, k)): len(v) for k, v in self._ready.items() if v},
                "refilling": sum(self._refilling.values()),
                "jobs": sum(1 for f in self._jobs.values() if not f.done()),
            }

    def shutdown(self) -> None:
        self._live.shutdown(wait=False, cancel_futures=True)
        self._refill.shutdown(wait=False, cancel_futures=True)
