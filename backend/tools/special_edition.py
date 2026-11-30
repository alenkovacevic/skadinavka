#!/usr/bin/env python3
"""Special-edition puzzles for events: one hand-picked grid with event words,
event clues and a fixed (multi-word) solution, served under a fixed code.

An event file (data/events/<code>.json) lists the event words and their clues.
They are added to the current pack in memory only, as a hidden topic, so the
published pack and normal puzzles never see them.

  search  build many grids and rank them by event words; writes candidates.txt
  build   build the chosen seed, apply clue overrides, write <code>.json and
          <code>.sql (paste into the Neon SQL editor); --local also saves it to
          the local SQLite store for `make dev-api`

Usage:
  python tools/special_edition.py ../data/events/htf2026.json search --seeds 600
  python tools/special_edition.py ../data/events/htf2026.json build --seed 123 --local
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path
from typing import Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "backend" / "tools"))

from skandi.cells import TOKEN_ID, display, to_cells  # noqa: E402
from skandi.generator import GenerationError, Options  # noqa: E402
from skandi.pack import Pack, Topic, Word, latest_pack_version, load_pack_version  # noqa: E402
from skandi.puzzle import build_puzzle, decode_answers, encode_answers  # noqa: E402
from skandi.validate import check_puzzle  # noqa: E402
from build_pack import clue_problems  # noqa: E402

OUT = ROOT / "var" / "special"


def load_event(path: Path) -> Dict:
    ev = json.loads(path.read_text(encoding="utf-8"))
    problems = []
    for e in ev["words"]:
        for c in e["clues"]:
            for level, msg in clue_problems(display(e["answer"]), c, name=bool(e.get("person"))):
                if level == "error":
                    problems.append(f"{e['answer']}: {c!r}: {msg}")
    for ans, c in ev.get("overrides", {}).items():
        for level, msg in clue_problems(display(ans), c):
            if level == "error":
                problems.append(f"override {ans}: {c!r}: {msg}")
    if problems:
        raise SystemExit("event clues fail the pack rules:\n  " + "\n  ".join(problems))
    return ev


def event_pack(base: Pack, ev: Dict) -> Pack:
    """The base pack plus the event words as a hidden topic. Words already in the
    pack keep their id and clues and get the event clues bound to the topic, so a
    puzzle on the topic always shows the event clue."""
    topic = ev["topic"]
    # include_topics: whole pack topics that join the event theme with their own clues
    include = set(ev.get("include_topics", []))
    words = [replace(w, topics=w.topics | {topic}) if w.topics & include else w for w in base.words]
    index = {w.answer: i for i, w in enumerate(words)}
    next_id = max(w.id for w in words) + 1
    for e in ev["words"]:
        answer, cells = display(e["answer"]), tuple(to_cells(e["answer"]))
        clues = tuple(e["clues"])
        if answer in index:
            w = words[index[answer]]
            cts = w.clue_topics or (None,) * len(w.clues)
            words[index[answer]] = replace(w, topics=w.topics | {topic}, clues=w.clues + clues,
                                           clue_topics=cts + (topic,) * len(clues))
        else:
            words.append(Word(id=next_id, answer=answer, cells=cells,
                              tokens=tuple(TOKEN_ID[c] for c in cells), topics=frozenset({topic}),
                              band=int(e.get("band", 1)), clues=clues, filler=False,
                              clue_topics=(topic,) * len(clues)))
            index[answer] = len(words) - 1
            next_id += 1
    topics = base.topics + [Topic(topic, ev["title"], "", hidden=True)]
    # rare letters the solution needs (F, H in Bosnian): favour words that have them
    # and the event words more than a normal topic (topic_boost: extra factor on top of it)
    letter_boost = ev.get("letter_boost", {})
    event_boost = float(ev.get("topic_boost", 1.0))
    boost = {}
    own = {display(e["answer"]) for e in ev["words"]}
    for w in words:
        f = event_boost if w.answer in own else 1.0
        for t in set(w.cells):
            f *= letter_boost.get(t, 1.0)
        if f != 1.0:
            boost[w.id] = f
    return Pack(f"{base.version}+{ev['code']}", base.language, topics, words, boost=boost)


def options(ev: Dict) -> Options:
    # a high topic target makes the filler compare every fill it finds
    return Options(size=ev["size"], topic=ev["topic"], difficulty=ev["difficulty"],
                   solution=True, title_area=True, min_topic_share=0.9)


# ------------------------------------------------------------------ search

_W: Dict = {}


def _init(event_path: str) -> None:
    ev = load_event(Path(event_path))
    _W["ev"], _W["pack"] = ev, event_pack(load_pack_version(latest_pack_version("bs")), ev)


def _try(seed: int) -> Optional[Dict]:
    ev, pack = _W["ev"], _W["pack"]
    try:
        p = build_puzzle(pack, options(ev), seed, fills=3, solution_text=ev["solution"])
    except GenerationError:
        return None
    return _summary(seed, p, _event_clues(ev))


def _event_clues(ev: Dict) -> set:
    return {c for e in ev["words"] for c in e["clues"]}


def _summary(seed: int, p: Dict, event_clues: set) -> Dict:
    return {"seed": seed, "words": len(p["clues"]),
            "event": sum(1 for c in p["clues"] if c["text"] in event_clues),
            "theme": sum(1 for c in p["clues"] if c["onTopic"]),
            "two": sum(1 for c in p["clues"] if c["length"] == 2),
            "fillers": p["stats"].get("fillerShare", 0), "puzzle": p}


def _score(r: Dict) -> Tuple:
    # event clues count double, theme words (event + included topics) once;
    # then fewest 2-letter answers, then fewest fillers
    return (2 * r["event"] + r["theme"], -r["two"], -r["fillers"])


def ascii_grid(p: Dict) -> str:
    W = p["width"]
    letters = decode_answers(p["answers"], p["code"])
    sol = {r * W + c: k for k, (r, c) in enumerate(p["solution"]["cells"])} if p["solution"] else {}
    rows = []
    for r in range(p["height"]):
        row = []
        for c in range(W):
            i = r * W + c
            kind = p["cells"][i]
            cell = {"C": "##", "B": "..", "F": "  "}.get(kind) or letters[i].ljust(2)
            row.append(cell.lower() if i in sol else cell)
        rows.append(" ".join(row))
    return "\n".join(rows)


def describe(r: Dict) -> str:
    p = r["puzzle"]
    on = sorted({c["text"] + " → " + str(c["length"]) for c in p["clues"] if c["onTopic"]})
    head = (f"seed {r['seed']}: {r['event']} event clues, {r['theme']} theme words of {r['words']}, "
            f"{r['two']} two-letter, filler share {r['fillers']}")
    return head + "\n" + ascii_grid(p) + "\n  " + "\n  ".join(on) + "\n"


def search(event_path: Path, seeds: int, start: int, top: int, workers: int) -> None:
    ev = load_event(event_path)
    out = OUT / ev["code"]
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    results: List[Dict] = []
    with ProcessPoolExecutor(max_workers=workers, initializer=_init, initargs=(str(event_path),)) as ex:
        for k, r in enumerate(ex.map(_try, range(start, start + seeds), chunksize=4), 1):
            if r:
                results.append(r)
            if k % 50 == 0:
                best = max(results, key=_score, default=None)
                print(f"  {k}/{seeds} seeds, {len(results)} spell the solution"
                      + (f", best {best['event']} event clues + {best['theme']} theme words" if best else ""),
                      flush=True)
    results.sort(key=_score, reverse=True)
    text = [f"{ev['title']}: {len(results)} of {seeds} seeds spell {ev['solution']!r} "
            f"({time.time() - t0:.0f} s). Lower-case letters are the solution cells.\n"]
    text += [describe(r) for r in results[:top]]
    (out / "candidates.txt").write_text("\n".join(text), encoding="utf-8")
    print("\n".join(text[:1] + [describe(r).split("\n")[0] for r in results[:top]]))
    print(f"\nwritten {out / 'candidates.txt'}")


# ------------------------------------------------------------------- build

def finalize(p: Dict, ev: Dict, base: Pack, pack: Pack) -> Dict:
    """Turn a generated puzzle into the special edition: fixed code, title and
    edition labels, event clue keys, overrides; options without the hidden topic
    so the player's "new puzzle" asks for a normal one."""
    code = ev["code"]
    letters = decode_answers(p["answers"], p["code"])
    p["answers"] = encode_answers(letters, code)
    p["code"] = code
    p["pack"] = base.version
    p["title"] = ev["title"]
    p["options"]["topic"] = None
    p["edition"] = {"code": code, "kicker": ev["kicker"], "subtitle": ev["subtitle"]}
    W = p["width"]
    overrides = {display(k): v for k, v in ev.get("overrides", {}).items()}
    for n, clue in enumerate(p["clues"]):
        cells = [letters[(clue["row"] + (k if clue["dir"] == "down" else 0)) * W
                         + clue["col"] + (k if clue["dir"] == "right" else 0)] for k in range(clue["length"])]
        answer = "".join(cells)
        if answer in overrides:
            clue["text"] = overrides[answer]
            clue["onTopic"] = True
        # event clues are not in the published pack: give them keys of their own
        # (reports still work; the API's seen-clue swap skips editions)
        if clue["onTopic"]:
            clue["clueKey"] = f"{code}:{n}"
    problems = check_puzzle(p, pack)
    if problems:
        raise SystemExit("puzzle check failed:\n  " + "\n  ".join(problems))
    return p


def sql_for(p: Dict) -> str:
    grid = json.dumps(p, ensure_ascii=False)
    opts = json.dumps(p["options"])
    assert "$edition$" not in grid
    return (
        "-- Special edition " + p["code"] + ": paste into the Neon SQL editor.\n"
        "INSERT INTO puzzle (code, pack, seed, options, grid, created_at)\n"
        f"VALUES ('{p['code']}', '{p['pack']}', {p['seed']}, $edition${opts}$edition$,\n"
        f"        $edition${grid}$edition$, extract(epoch from now()))\n"
        "ON CONFLICT (code) DO UPDATE SET pack = EXCLUDED.pack, seed = EXCLUDED.seed,\n"
        "  options = EXCLUDED.options, grid = EXCLUDED.grid;\n"
    )


def save_local(p: Dict) -> Path:
    db = Path(os.environ.get("SKANDI_DB") or ROOT / "var" / "skandi.db")
    # the API creates the tables on start; make sure they exist for a fresh checkout
    from api.store import Store
    Store(db)
    con = sqlite3.connect(str(db))
    con.execute("INSERT OR REPLACE INTO puzzle (code, pack, seed, options, grid, created_at) VALUES (?,?,?,?,?,?)",
                (p["code"], p["pack"], p["seed"], json.dumps(p["options"]),
                 json.dumps(p, ensure_ascii=False), time.time()))
    con.commit()
    con.close()
    return db


def build(event_path: Path, seed: int, local: bool) -> None:
    ev = load_event(event_path)
    base = load_pack_version(latest_pack_version("bs"))
    pack = event_pack(base, ev)
    p = build_puzzle(pack, options(ev), seed, fills=3, solution_text=ev["solution"])
    p = finalize(p, ev, base, pack)
    out = OUT / ev["code"]
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{ev['code']}.json").write_text(json.dumps(p, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / f"{ev['code']}.sql").write_text(sql_for(p), encoding="utf-8")
    print(describe(_summary(seed, p, _event_clues(ev) | set(ev.get("overrides", {}).values()))))
    print("all clues:")
    for c in sorted(p["clues"], key=lambda c: (c["clueRow"], c["clueCol"], c["dir"])):
        print(f"  {c['id']:>8} {'*' if c['onTopic'] else ' '} {c['text']}")
    print(f"\nwritten {out / (ev['code'] + '.json')} and {out / (ev['code'] + '.sql')}")
    if local:
        print(f"saved to {save_local(p)}: open /p/{ev['code']}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("event", type=Path)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search")
    s.add_argument("--seeds", type=int, default=400)
    s.add_argument("--start", type=int, default=1)
    s.add_argument("--top", type=int, default=8)
    s.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    b = sub.add_parser("build")
    b.add_argument("--seed", type=int, required=True)
    b.add_argument("--local", action="store_true", help="also save to the local SQLite store")
    a = ap.parse_args()
    if a.cmd == "search":
        search(a.event.resolve(), a.seeds, a.start, a.top, a.workers)
    else:
        build(a.event.resolve(), a.seed, a.local)


if __name__ == "__main__":
    main()
