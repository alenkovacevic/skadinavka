#!/usr/bin/env python3
"""Pick the words that get clues next (e.g. 10,000 for version 1).

Order of preference:
  1. topic words (from data/bs/lexicon_topics.tsv), most frequent first, up to --per-topic each
  2. general words, most frequent first
Limits keep the grid-friendly mix: adverbs <= 8%, adjectives <= 25%, 11+ cell words <= 12%.
Words that already have clues in the newest pack are skipped.

Output: data/bs/selected_words.tsv (answer, pos, cells, freq_rank, topics)
Usage:  python backend/tools/select_words.py [--total 10000] [--per-topic 900]
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from skandi.pack import PACK_DIR, latest_pack_version  # noqa: E402

LEXICON = ROOT / "data" / "bs" / "lexicon.tsv"
TOPICS = ROOT / "data" / "bs" / "lexicon_topics.tsv"
OUT = ROOT / "data" / "bs" / "selected_words.tsv"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--total", type=int, default=10000)
    ap.add_argument("--per-topic", type=int, default=900)
    a = ap.parse_args()

    pack = json.loads((PACK_DIR / f"{latest_pack_version('bs')}.json").read_text(encoding="utf-8"))
    have = {w["answer"] for w in pack["words"]}
    lex = {r["answer"]: r for r in csv.DictReader(open(LEXICON, encoding="utf-8"), delimiter="\t")}
    tagged = {r["answer"]: r["topics"] for r in csv.DictReader(open(TOPICS, encoding="utf-8"), delimiter="\t")}

    pool = []
    for ans, topics in tagged.items():
        r = lex.get(ans)
        if not r or r["review"] or ans in have or not 3 <= int(r["cells"]) <= 12:
            continue
        pool.append({"answer": ans, "pos": r["pos"].split("|")[0], "cells": int(r["cells"]),
                     "rank": int(r["freq_rank"]), "topics": topics})
    pool.sort(key=lambda w: w["rank"])

    caps = {"adv": 0.08 * a.total, "adj": 0.25 * a.total}
    long_cap = 0.12 * a.total
    chosen, seen = [], set()
    pos_n, long_n = collections.Counter(), 0
    per_topic = collections.Counter()

    def take(w) -> bool:
        nonlocal long_n
        if w["answer"] in seen or len(chosen) >= a.total:
            return False
        if w["pos"] in caps and pos_n[w["pos"]] >= caps[w["pos"]]:
            return False
        if w["cells"] >= 11 and long_n >= long_cap:
            return False
        chosen.append(w)
        seen.add(w["answer"])
        pos_n[w["pos"]] += 1
        long_n += w["cells"] >= 11
        return True

    for w in pool:                                   # 1. topic words
        tops = [t for t in w["topics"].split(",") if t]
        if tops and all(per_topic[t] < a.per_topic for t in tops) and take(w):
            for t in tops:
                per_topic[t] += 1
    for w in pool:                                   # 2. general words by frequency
        if len(chosen) >= a.total:
            break
        take(w)

    chosen.sort(key=lambda w: w["rank"])
    with OUT.open("w", encoding="utf-8") as f:
        f.write("answer\tpos\tcells\tfreq_rank\ttopics\n")
        for w in chosen:
            f.write(f"{w['answer']}\t{w['pos']}\t{w['cells']}\t{w['rank']}\t{w['topics']}\n")
    print(f"selected {len(chosen)} of {len(pool)} candidates -> {OUT.relative_to(ROOT)}")
    print("per topic:", dict(per_topic), "| general:", sum(1 for w in chosen if not w["topics"]))
    print("by POS:", dict(pos_n))
    print("by length:", dict(sorted(collections.Counter(w["cells"] for w in chosen).items())))


if __name__ == "__main__":
    main()
