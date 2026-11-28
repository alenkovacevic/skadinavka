"""Turn a filled grid into the puzzle JSON shared by the web player and (later) the PDF."""
from __future__ import annotations

import base64
import hashlib
import json
import random
import time
from dataclasses import asdict
from typing import Dict, List, Optional, Tuple

from .generator import Fill, Options, fill
from .pack import Pack

FORMAT_VERSION = 1


def puzzle_code(pack_version: str, seed: int, opts: Options) -> str:
    """Short, stable code: same pack + seed + options always gives the same code."""
    key = f"{pack_version}|{seed}|{opts.size}|{opts.topic or ''}|{opts.difficulty}|{int(opts.solution)}|{int(opts.title_area)}"
    digest = hashlib.sha1(key.encode()).digest()
    return base64.b32encode(digest).decode().lower().rstrip("=")[:8]


def encode_answers(tokens: List[str], code: str) -> str:
    """Light obfuscation so answers are not readable in the page source. Not a secret."""
    raw = ",".join(tokens).encode("utf-8")
    key = code.encode()
    out = bytes(b ^ key[i % len(key)] for i, b in enumerate(raw))
    return base64.b64encode(out).decode()


def decode_answers(blob: str, code: str) -> List[str]:
    raw = base64.b64decode(blob)
    key = code.encode()
    return bytes(b ^ key[i % len(key)] for i, b in enumerate(raw)).decode("utf-8").split(",")


def _pick_clue(word, difficulty: str, rng: random.Random) -> Tuple[int, str]:
    """A clue written for this difficulty if the word has one, else any of its clues.
    The index always refers to `word.clues`, so report keys stay stable."""
    pool = word.clues_by_level.get(difficulty) or word.clues
    text = pool[rng.randrange(len(pool))]
    return word.clues.index(text), text


def _pick_solution(pack: Pack, f: Fill, opts: Options, rng: random.Random) -> Optional[Dict]:
    """A topic word (else a common word) that can be spelled with letters already in the grid."""
    used = {p.word_id for p in f.placements}
    by_token: Dict[str, List[Tuple[int, int]]] = {}
    for r, row in enumerate(f.grid):
        for c, v in enumerate(row):
            if v not in ("#", ".", "*"):
                by_token.setdefault(v, []).append((r, c))
    max_len = 9 if f.width >= 13 else 7

    def ok(w) -> bool:
        return (w.id not in used and not w.filler and 5 <= len(w.cells) <= max_len
                and all(len(by_token.get(t, ())) >= w.cells.count(t) for t in set(w.cells)))

    pools = []
    if opts.topic:
        pools.append([w for w in pack.words if opts.topic in w.topics and ok(w)])
    pools.append([w for w in pack.words if w.band == 1 and ok(w)])
    for pool in pools:
        if not pool:
            continue
        pool.sort(key=lambda w: w.id)
        word = rng.choice(pool)
        taken = set()
        cells = []
        for t in word.cells:
            options = [rc for rc in by_token[t] if rc not in taken]
            rc = rng.choice(options)
            taken.add(rc)
            cells.append(list(rc))
        return {"wordId": word.id, "length": len(word.cells), "cells": cells}
    return None


def build_puzzle(pack: Pack, opts: Options, seed: int) -> Dict:
    t0 = time.perf_counter()
    f = fill(pack, opts, seed)
    gen_ms = (time.perf_counter() - t0) * 1000
    rng = random.Random(seed * 7919 + 17)
    code = puzzle_code(pack.version, seed, opts)
    words = {w.id: w for w in pack.words}

    clues = []
    for p in f.placements:
        w = words[p.word_id]
        idx, text = _pick_clue(w, opts.difficulty, rng)
        clues.append({
            "id": f"{p.dir[0]}{p.clue_row}-{p.clue_col}",
            "dir": p.dir,
            "clueRow": p.clue_row,
            "clueCol": p.clue_col,
            "row": p.row,
            "col": p.col,
            "length": p.length,
            "text": text,
            "clueKey": f"{w.id}:{idx}",
            "onTopic": bool(opts.topic and opts.topic in w.topics),
        })

    cells: List[str] = []   # L letter, C clue, B blank frame, F title area
    tokens: List[str] = []
    for row in f.grid:
        for v in row:
            kind = {"#": "C", ".": "B", "*": "F"}.get(v, "L")
            cells.append(kind)
            tokens.append(v if kind == "L" else "")

    topic = pack.topic(opts.topic) if opts.topic else None
    solution = _pick_solution(pack, f, opts, rng) if opts.solution else None
    if solution:
        solution.pop("wordId")

    return {
        "format": FORMAT_VERSION,
        "code": code,
        "pack": pack.version,
        "language": pack.language,
        "seed": seed,
        "options": {k: v for k, v in asdict(opts).items()
                    if k in ("size", "topic", "difficulty", "solution", "title_area")},
        "title": topic.name if topic else "Skandinavka",
        "width": f.width,
        "height": f.height,
        "titleArea": {"rows": f.title_area[0], "cols": f.title_area[1]} if f.title_area else None,
        "cells": cells,
        "clues": clues,
        "answers": encode_answers(tokens, code),
        "solution": solution,
        "stats": {
            "words": len(f.placements),
            "topicShare": round(f.topic_share, 3),
            "twoLetterShare": round(f.two_letter_share, 3),
            "attempts": f.attempts,
            "nodes": f.nodes,
            **{k: v for k, v in f.stats.items() if k != "words"},
            "genMs": round(gen_ms),
        },
    }


def puzzle_json(puzzle: Dict) -> str:
    return json.dumps(puzzle, ensure_ascii=False, separators=(",", ":"))
