"""Turn a filled grid into the puzzle JSON shared by the web player and (later) the PDF."""
from __future__ import annotations

import base64
import hashlib
import json
import random
import time
from dataclasses import asdict, replace
from typing import Dict, FrozenSet, List, Optional, Set, Tuple

from .cells import to_cells
from .generator import Fill, GenerationError, Options, fill
from .pack import Pack, clue_fits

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


def _pick_clue(word, difficulty: str, rng: random.Random,
               topic: Optional[str] = None) -> Tuple[int, str]:
    """For a word with topic-bound clues: a clue bound to the puzzle's topic, else an
    unbound one, else (general puzzle) any. Otherwise a clue written for this
    difficulty if the word has one, else any of its clues.
    The index always refers to `word.clues`, so report keys stay stable."""
    if any(ct is not None for ct in word.clue_topics):
        # Indexes, not texts: a person in two topics has the same name bound to each.
        own = [i for i, ct in enumerate(word.clue_topics) if topic is not None and ct == topic]
        free = [i for i, ct in enumerate(word.clue_topics) if ct is None]
        free_text = {word.clues[i]: i for i in reversed(free)}
        leveled = [free_text[c] for c in word.clues_by_level.get(difficulty, ()) if c in free_text]
        pool = own or leveled or free or list(range(len(word.clues)))
        i = pool[rng.randrange(len(pool))]
        return i, word.clues[i]
    pool = word.clues_by_level.get(difficulty) or word.clues
    text = pool[rng.randrange(len(pool))]
    return word.clues.index(text), text


def swap_seen_clues(puzzle: Dict, pack: Pack, seen: Set[str],
                    hidden: FrozenSet[str] = frozenset()) -> Dict:
    """Replace clues the player already saw in other puzzles (`seen`: clueKeys) with
    another clue of the same answer that fits the puzzle's topic: the topic's own
    clue first, then one written for the difficulty, then any. Short answers recur
    across grids, so this keeps them from feeling repeated. The choice depends only on
    the code, the clue and `seen`, so a reload shows the same clues."""
    if not seen or puzzle.get("pack") != pack.version:
        return puzzle
    opts = puzzle.get("options", {})
    topic, difficulty = opts.get("topic"), opts.get("difficulty", "medium")
    for clue in puzzle["clues"]:
        if clue["clueKey"] not in seen:
            continue
        wid = int(clue["clueKey"].split(":")[0])
        if not 0 <= wid < len(pack.words) or pack.words[wid].id != wid:
            continue
        w = pack.words[wid]
        cts = w.clue_topics or (None,) * len(w.clues)
        ok = [i for i, ct in enumerate(cts)
              if clue_fits(ct, topic, pack.fills)
              and f"{wid}:{i}" not in seen and f"{wid}:{i}" not in hidden
              and w.clues[i] != clue["text"]]
        if not ok:
            continue
        own = [i for i in ok if topic is not None and cts[i] == topic]
        level = set(w.clues_by_level.get(difficulty, ()))
        leveled = [i for i in ok if w.clues[i] in level]
        pool = own or leveled or ok
        i = pool[random.Random(f"{puzzle['code']}:{clue['id']}").randrange(len(pool))]
        clue["text"], clue["clueKey"] = w.clues[i], f"{wid}:{i}"
    return puzzle


def _pick_solution(pack: Pack, f: Fill, opts: Options, rng: random.Random) -> Optional[Dict]:
    """A topic word (else a common word) that can be spelled with letters already in the grid."""
    used = {p.word_id for p in f.placements}
    by_token = _letter_cells(f)
    max_len = 9 if max(f.width, f.height) >= 13 else 7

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
        out = {"wordId": word.id, "length": len(word.cells), "cells": cells}
        if word.breaks:  # RADOVATI SE as the solution: show it as two words
            ends = [*word.breaks, len(word.cells)]
            out["words"] = [b - a for a, b in zip([0, *word.breaks], ends)]
        return out
    return None


def _letter_cells(f: Fill) -> Dict[str, List[Tuple[int, int]]]:
    by_token: Dict[str, List[Tuple[int, int]]] = {}
    for r, row in enumerate(f.grid):
        for c, v in enumerate(row):
            if v not in ("#", ".", "*"):
                by_token.setdefault(v, []).append((r, c))
    return by_token


def fixed_solution(f: Fill, text: str, rng: random.Random) -> Optional[Dict]:
    """A given solution, one or more words ("HACK THE FUTURE"), spelled with letters
    already in the grid. `words` holds each word's length so the player can show the
    gaps. None when the grid lacks some letter."""
    words = [to_cells(w) for w in text.split()]
    by_token = _letter_cells(f)
    need: Dict[str, int] = {}
    for t in (t for w in words for t in w):
        need[t] = need.get(t, 0) + 1
    if any(len(by_token.get(t, ())) < n for t, n in need.items()):
        return None
    taken: Set[Tuple[int, int]] = set()
    cells = []
    for t in (t for w in words for t in w):
        rc = rng.choice([rc for rc in by_token[t] if rc not in taken])
        taken.add(rc)
        cells.append(list(rc))
    return {"length": len(cells), "cells": cells, "words": [len(w) for w in words]}


def build_puzzle(pack: Pack, opts: Options, seed: int, fills: Optional[int] = None,
                 solution_text: Optional[str] = None) -> Dict:
    """`solution_text` fixes the hidden solution (special editions) instead of picking
    a word from the pack; GenerationError if the grid cannot spell it."""
    t0 = time.perf_counter()
    if solution_text:  # the grid must hold every letter of the fixed solution
        opts = replace(opts, letters=tuple(t for w in solution_text.split() for t in to_cells(w)))
    f = fill(pack, opts, seed, fills)
    gen_ms = (time.perf_counter() - t0) * 1000
    rng = random.Random(seed * 7919 + 17)
    code = puzzle_code(pack.version, seed, opts)
    words = {w.id: w for w in pack.words}

    clues = []
    for p in f.placements:
        w = words[p.word_id]
        idx, text = _pick_clue(w, opts.difficulty, rng, opts.topic)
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
            # RADOVATI SE: the player draws a dotted line where the second word starts
            **({"breaks": list(w.breaks)} if w.breaks and p.length == len(w.cells) else {}),
        })

    cells: List[str] = []   # L letter, C clue, B blank frame, F title area
    tokens: List[str] = []
    for row in f.grid:
        for v in row:
            kind = {"#": "C", ".": "B", "*": "F"}.get(v, "L")
            cells.append(kind)
            tokens.append(v if kind == "L" else "")

    topic = pack.topic(opts.topic) if opts.topic else None
    if solution_text:
        solution = fixed_solution(f, solution_text, rng)
        if solution is None:
            raise GenerationError(f"grid cannot spell the solution {solution_text!r}")
    else:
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
