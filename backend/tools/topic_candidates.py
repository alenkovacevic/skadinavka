#!/usr/bin/env python3
"""Pool of new short topic words that would raise the topic share of puzzles.

Sources:
  qwen   lexicon words with a topic in data/bs/lexicon_topics.tsv (not proper nouns)
  list   hand-written data/bs/candidates/<topic>.txt (ANSWER;note per line)
Words already in the newest pack, in exclude.txt, or longer than --max-cells are left out;
a word from several sources becomes one candidate with all its topics.

Output: data/bs/topic_candidates.tsv      every candidate
        data/bs/selected_candidates.tsv   the first --per-topic per topic, shortest first,
                                          in select_words.py format for local_clues.py
Usage:  python backend/tools/topic_candidates.py [--max-cells 7] [--per-topic 150]
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Set, Tuple

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from skandi.cells import CellError, display, to_cells  # noqa: E402
from skandi.pack import PACK_DIR, latest_pack_version  # noqa: E402

SRC = ROOT / "data" / "bs"
NO_RANK = 999999


@dataclass(frozen=True)
class Candidate:
    answer: str
    cells: int
    topics: Tuple[str, ...]
    source: str      # "qwen", "list" or "qwen+list"
    pos: str
    freq_rank: int


def collect(pack_answers: Set[str], excluded: Set[str], lexicon: Dict[str, Dict],
            qwen_topics: Dict[str, List[str]], lists: Dict[str, List[str]],
            max_cells: int = 7) -> List[Candidate]:
    found: Dict[str, Dict] = {}

    def add(answer: str, topics: List[str], source: str) -> None:
        answer = display(answer)
        if answer in pack_answers or answer in excluded:
            return
        row = lexicon.get(answer)
        try:
            cells = int(row["cells"]) if row else len(to_cells(answer))
        except CellError:
            return
        if not 2 <= cells <= max_cells:
            return
        e = found.setdefault(answer, {"topics": set(), "sources": set(), "cells": cells,
                                      "pos": row["pos"] if row else "noun",
                                      "rank": int(row["freq_rank"]) if row else NO_RANK})
        e["topics"] |= set(topics)
        e["sources"].add(source)

    for answer, topics in qwen_topics.items():
        row = lexicon.get(answer)
        if topics and row and "propn" not in row["pos"]:
            add(answer, topics, "qwen")
    for topic, answers in lists.items():
        for answer in answers:
            add(answer, [topic], "list")

    out = [Candidate(a, e["cells"], tuple(sorted(e["topics"])),
                     "+".join(s for s in ("qwen", "list") if s in e["sources"]), e["pos"], e["rank"])
           for a, e in found.items()]
    return sorted(out, key=lambda c: (c.topics, c.cells, c.freq_rank, c.answer))


def _read_inputs():
    pack = json.loads((PACK_DIR / f"{latest_pack_version('bs')}.json").read_text(encoding="utf-8"))
    pack_answers = {w["answer"] for w in pack["words"]}
    excluded = {display(ln.split(";")[0]) for ln in (SRC / "exclude.txt").read_text(encoding="utf-8").splitlines()
                if ln.strip() and not ln.startswith("#")}
    with (SRC / "lexicon.tsv").open(encoding="utf-8") as f:
        lexicon = {r["answer"]: r for r in csv.DictReader(f, delimiter="\t")}
    qwen: Dict[str, List[str]] = {}
    with (SRC / "lexicon_topics.tsv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            qwen[r["answer"]] = [t for t in (r["topics"] or "").split(",") if t and t != "opce"]
    lists: Dict[str, List[str]] = {}
    for path in sorted((SRC / "candidates").glob("*.txt")):
        lists[path.stem] = [ln.split(";")[0].strip() for ln in path.read_text(encoding="utf-8").splitlines()
                            if ln.strip() and not ln.startswith("#")]
    return pack_answers, excluded, lexicon, qwen, lists


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--max-cells", type=int, default=7)
    ap.add_argument("--per-topic", type=int, default=150)
    args = ap.parse_args()
    cands = collect(*_read_inputs(), max_cells=args.max_cells)

    with (SRC / "topic_candidates.tsv").open("w", encoding="utf-8") as f:
        f.write("answer\tcells\ttopics\tsource\tpos\tfreq_rank\n")
        for c in cands:
            f.write(f"{c.answer}\t{c.cells}\t{','.join(c.topics)}\t{c.source}\t{c.pos}\t{c.freq_rank}\n")

    per: Dict[str, List[Candidate]] = {}
    for c in sorted(cands, key=lambda c: (c.cells, c.freq_rank, c.answer)):
        per.setdefault(c.topics[0], []).append(c)
    chosen = [c for t in sorted(per) for c in per[t][:args.per_topic]]
    with (SRC / "selected_candidates.tsv").open("w", encoding="utf-8") as f:
        f.write("answer\tpos\tcells\tfreq_rank\ttopics\n")
        for c in chosen:
            f.write(f"{c.answer}\t{c.pos}\t{c.cells}\t{c.freq_rank}\t{','.join(c.topics)}\n")

    bands = [(2, 2, "2"), (3, 3, "3"), (4, 4, "4"), (5, 5, "5"), (6, args.max_cells, f"6-{args.max_cells}")]
    print(f"{len(cands)} candidates, {len(chosen)} selected (data/bs/selected_candidates.tsv)")
    print("| topic | " + " | ".join(b[2] for b in bands) + " | ≤5 cells | selected |")
    print("|---|" + "---|" * (len(bands) + 2))
    for t in sorted({t for c in cands for t in c.topics}):
        mine = [c for c in cands if t in c.topics]
        row = [sum(lo <= c.cells <= hi for c in mine) for lo, hi, _ in bands]
        print(f"| {t} | " + " | ".join(map(str, row)) + f" | {sum(c.cells <= 5 for c in mine)} | "
              f"{len(per.get(t, [])[:args.per_topic])} |")


if __name__ == "__main__":
    main()
