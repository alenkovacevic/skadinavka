#!/usr/bin/env python3
"""Build a versioned dictionary pack from data/<lang>/*.txt.

Each .txt file is one topic (file name = topic slug). Two files are special:
  opce.txt   general vocabulary, no topic
  fileri.txt short fillers (symbols, codes, pronouns), capped per puzzle

Line format:  ANSWER;clue[;band]     band 1 common (default), 2 medium, 3 rare
A "|" inside the answer marks a non-digraph boundary: NAD|ŽIVJETI.

Usage: python tools/build_pack.py bs [--version 2] [--strict]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from skandi.cells import CellError, display, normalise, to_cells  # noqa: E402

MAX_CELLS = 15
MAX_CLUE = 40
SPECIAL = {"opce", "fileri"}


def clue_problems(answer: str, clue: str) -> list:
    """Spec rule: the clue must not contain the answer or a word from the same root."""
    out = []
    if len(clue) > MAX_CLUE:
        out.append(("error", f"clue is {len(clue)} chars (max {MAX_CLUE})"))
    plain = normalise(clue)
    words = re.findall(r"[A-ZČĆŽŠĐ]+", plain)
    if len(answer) >= 3 and answer in words:
        out.append(("error", "clue contains the answer"))
    elif len(answer) >= 4:
        root = answer[:4]
        hits = [w for w in words if w.startswith(root)]
        if hits:
            out.append(("warn", f"clue word {hits[0]} shares the root {root}"))
    if re.search(r"[^\x00-\x7FčćžšđČĆŽŠĐöüäéá–—…]", clue):
        out.append(("error", "clue has characters outside the BCS Latin alphabet"))
    return out


def build(lang: str, version: Optional[int], strict: bool) -> Path:
    src = ROOT / "data" / lang
    meta = json.loads((src / "topics.json").read_text(encoding="utf-8"))
    topic_slugs = {t["slug"] for t in meta["topics"]}
    entries: dict = {}
    errors, warnings = [], []

    for path in sorted(src.glob("*.txt")):
        slug = path.stem
        if slug not in SPECIAL and slug not in topic_slugs:
            errors.append(f"{path.name}: no topic '{slug}' in topics.json")
            continue
        topic = None if slug in SPECIAL else slug
        filler = slug == "fileri"
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            where = f"{path.name}:{n}"
            parts = [p.strip() for p in line.split(";")]
            if len(parts) < 2 or not parts[0] or not parts[1]:
                errors.append(f"{where}: expected ANSWER;clue")
                continue
            raw, clue = parts[0], parts[1]
            band = int(parts[2]) if len(parts) > 2 and parts[2] else 1
            try:
                cells = to_cells(raw)
            except CellError as e:
                errors.append(f"{where}: {e}")
                continue
            if not 2 <= len(cells) <= MAX_CELLS:
                errors.append(f"{where}: {raw} has {len(cells)} cells")
                continue
            answer = display(raw)
            bad = False
            for level, msg in clue_problems(answer, clue):
                (errors if level == "error" else warnings).append(f"{where}: {answer} — {msg}")
                bad = bad or level == "error"
            if bad:
                continue
            key = tuple(cells)
            e = entries.setdefault(key, {"answer": answer, "cells": cells, "topics": set(),
                                         "band": band, "clues": [], "filler": True})
            if topic:
                e["topics"].add(topic)
            e["filler"] = e["filler"] and filler
            e["band"] = min(e["band"], band)
            if clue not in e["clues"]:
                e["clues"].append(clue)

    for msg in warnings:
        print("warn ", msg)
    for msg in errors:
        print("error", msg)
    if errors and strict:
        sys.exit(f"{len(errors)} errors; pack not written")

    words = []
    for i, e in enumerate(sorted(entries.values(), key=lambda e: e["answer"])):
        words.append({
            "id": i,
            "answer": e["answer"],
            "cells": e["cells"],
            "topics": sorted(e["topics"]),
            "band": e["band"],
            "clues": e["clues"],
            "filler": e["filler"],
        })

    out_dir = ROOT / "packs"
    out_dir.mkdir(exist_ok=True)
    if version is None:
        existing = [int(p.stem.split("-")[-1]) for p in out_dir.glob(f"{lang}-*.json")]
        version = max(existing, default=0) + 1
    name = f"{lang}-{version}"
    pack = {
        "version": name,
        "language": lang,
        "created": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "topics": meta["topics"],
        "words": words,
    }
    path = out_dir / f"{name}.json"
    path.write_text(json.dumps(pack, ensure_ascii=False, indent=0), encoding="utf-8")

    by_topic = {t: 0 for t in sorted(topic_slugs)}
    for w in words:
        for t in w["topics"]:
            by_topic[t] += 1
    lengths: dict = {}
    for w in words:
        lengths[len(w["cells"])] = lengths.get(len(w["cells"]), 0) + 1
    print(f"\nwrote {path.relative_to(ROOT)}: {len(words)} words, "
          f"{sum(len(w['clues']) for w in words)} clues, {len(warnings)} warnings, {len(errors)} errors")
    print("per topic:", ", ".join(f"{k} {v}" for k, v in by_topic.items()))
    print("by length:", ", ".join(f"{k}:{v}" for k, v in sorted(lengths.items())))
    return path


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("lang")
    ap.add_argument("--version", type=int)
    ap.add_argument("--strict", action="store_true")
    a = ap.parse_args()
    build(a.lang, a.version, a.strict)
