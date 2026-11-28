"""HTTP API for the skandinavka generator (spec: API v1)."""
from __future__ import annotations

import logging
import os
import secrets
import threading
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Deque, Dict, Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from skandi.generator import DIFFICULTIES, SIZES, Options
from skandi.pack import latest_pack_version, load_pack_version
from skandi.puzzle import build_puzzle

from .pool import PuzzlePool
from .store import open_store

ON_VERCEL = bool(os.environ.get("VERCEL"))
ROOT = Path(__file__).resolve().parents[2]
# Vercel's file system is read-only except /tmp; production uses Postgres (DATABASE_URL) anyway.
DB_PATH = Path(os.environ.get("SKANDI_DB") or ("/tmp/skandi.db" if ON_VERCEL else ROOT / "var" / "skandi.db"))
WEB_DIST = ROOT / "web" / "dist"
LIVE_LIMIT_PER_HOUR = int(os.environ.get("SKANDI_LIVE_LIMIT", "30"))
REPORT_HIDE_THRESHOLD = 3
# Sync mode builds each puzzle inside the request instead of in background worker
# processes. Serverless functions (Vercel) cannot keep a process pool or job state
# between requests, so sync mode is the default there.
SYNC = os.environ.get("SKANDI_SYNC", "1" if ON_VERCEL else "0") == "1"

logging.basicConfig(level=logging.INFO)
state: Dict = {}
_init_lock = threading.Lock()


def S() -> Dict:
    """App state (pack, store, pool), created on first use. Lifespan normally does
    this at startup; the lazy path covers runtimes that skip ASGI lifespan events."""
    if not state:
        with _init_lock:
            if not state:
                version = os.environ.get("SKANDI_PACK") or latest_pack_version("bs")
                pack = load_pack_version(version)
                store = open_store(DB_PATH)
                pool = None if SYNC else PuzzlePool(store, version, target=int(os.environ.get("SKANDI_POOL_TARGET", "3")))
                state.update(pack=pack, store=store, pool=pool)
                if pool and os.environ.get("SKANDI_WARM", "1") == "1":
                    # Warm the most common request: every topic, medium size and difficulty.
                    pool.warm([Options(size="medium", topic=t.slug) for t in pack.topics] + [Options(size="medium")])
    return state


@asynccontextmanager
async def lifespan(app: FastAPI):
    S()
    yield
    if state.get("pool"):
        state["pool"].shutdown()


app = FastAPI(title="Skandinavka generator", version="0.1.0", lifespan=lifespan)


# --------------------------------------------------------------- models

class PuzzleRequest(BaseModel):
    language: str = "bs"
    topic: Optional[str] = None
    size: str = "medium"
    difficulty: str = "medium"
    solution: bool = True


class ReportRequest(BaseModel):
    code: str = Field(..., max_length=16)
    clueId: str = Field(..., max_length=16)
    clueKey: str = Field(..., max_length=24)
    reason: str = Field(..., max_length=40)


# ------------------------------------------------------------ rate limit

_live_hits: Dict[str, Deque[float]] = defaultdict(deque)


def _allow_live(ip: str) -> bool:
    now = time.time()
    q = _live_hits[ip]
    while q and q[0] < now - 3600:
        q.popleft()
    if len(q) >= LIVE_LIMIT_PER_HOUR:
        return False
    q.append(now)
    return True


# --------------------------------------------------------------- routes

@app.get("/api/topics")
def topics(lang: str = "bs"):
    pack = S()["pack"]
    if lang != pack.language:
        raise HTTPException(404, f"language '{lang}' is not available yet")
    counts = pack.topic_counts()
    return {
        "pack": pack.version,
        "topics": [{"slug": t.slug, "name": t.name, "description": t.description, "words": counts[t.slug]}
                   for t in pack.topics],
        "sizes": {k: {"width": w, "height": h} for k, (w, h) in SIZES.items()},
        "difficulties": list(DIFFICULTIES),
    }


@app.post("/api/puzzles")
def create_puzzle(req: PuzzleRequest, request: Request):
    pack = S()["pack"]
    if req.language != pack.language:
        raise HTTPException(400, f"language '{req.language}' is not available yet")
    if req.topic and not pack.topic(req.topic):
        raise HTTPException(400, f"unknown topic '{req.topic}'")
    opts = Options(size=req.size, topic=req.topic or None, difficulty=req.difficulty, solution=req.solution)
    try:
        opts.validate()
    except ValueError as e:
        raise HTTPException(400, str(e))
    pool: Optional[PuzzlePool] = S()["pool"]
    if pool:
        code = pool.take(opts)
        if code:
            return {"status": "ready", "code": code}
    if not _allow_live(_client_ip(request)):
        raise HTTPException(429, "Previše novih skandinavki u kratkom vremenu. Pokušajte malo kasnije.")
    if pool:
        return {"status": "pending", "jobId": pool.start_job(opts)}
    # sync mode: build it now (about 2 s for a medium grid) and return the code
    puzzle = build_puzzle(pack, opts, secrets.randbelow(2**31))
    S()["store"].save_puzzle(puzzle)
    return {"status": "ready", "code": puzzle["code"]}


def _client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str):
    pool = S()["pool"]
    st = pool.job(job_id) if pool else None
    if st is None:
        raise HTTPException(404, "unknown job")
    return st


@app.get("/api/puzzles/{code}")
def get_puzzle(code: str):
    puzzle = S()["store"].get_puzzle(code)
    if puzzle is None:
        raise HTTPException(404, "puzzle not found")
    hidden = set(S()["store"].reported_clue_keys(REPORT_HIDE_THRESHOLD))
    if hidden:
        for clue in puzzle["clues"]:
            if clue["clueKey"] in hidden:
                clue["text"] = "(trag na provjeri)"
                clue["hidden"] = True
    return puzzle


@app.post("/api/reports", status_code=201)
def report(req: ReportRequest):
    if S()["store"].get_puzzle(req.code) is None:
        raise HTTPException(404, "puzzle not found")
    n = S()["store"].add_report(req.code, req.clueId, req.clueKey, req.reason)
    return {"ok": True, "reports": n}


@app.get("/api/health")
def health():
    st = S()
    return {"ok": True, "pack": st["pack"].version, "mode": "sync" if SYNC else "pool",
            "pool": st["pool"].stats() if st["pool"] else None}


# ------------------------------------------------------- built frontend

if WEB_DIST.exists():
    app.mount("/assets", StaticFiles(directory=WEB_DIST / "assets"), name="assets")

    @app.get("/{path:path}")
    def spa(path: str):
        f = WEB_DIST / path
        if path and f.is_file():
            return FileResponse(f)
        return FileResponse(WEB_DIST / "index.html")
