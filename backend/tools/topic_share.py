#!/usr/bin/env python3
"""Measure how on-topic generated puzzles are.

For each topic and size, build puzzles with seeds 0..N-1 and report:
  share       median share of answers from the topic
  share_min   lowest share
  two_letter  median count of 2-letter answers
  offtopic    median count of answers that may not appear in this topic's puzzles
  seconds     mean build time per puzzle
  failed      puzzles that could not be filled

Usage: python backend/tools/topic_share.py [--pack bs-3] [--sizes small,medium]
                                           [--topics bih,muzika] [--seeds 8] [--fills N]
"""
from __future__ import annotations

import argparse
import statistics
import sys
import time
from pathlib import Path
from typing import Dict, Optional

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from skandi import pack as pack_mod  # noqa: E402
from skandi.generator import GenerationError, Options, fill  # noqa: E402
from skandi.pack import Pack, latest_pack_version, load_pack_version  # noqa: E402


_FILLS: dict = {}


def _usable(word, topic: Optional[str]) -> bool:
    usable = getattr(pack_mod, "usable", None)
    return True if usable is None else usable(word, topic, _FILLS)


def measure(pack: Pack, topic: Optional[str], size: str, seeds: int,
            fills: Optional[int] = None) -> Dict[str, float]:
    global _FILLS
    _FILLS = pack.fills
    shares, twos, off, failed = [], [], [], 0
    t0 = time.perf_counter()
    for seed in range(seeds):
        extra = {} if fills is None else {"fills": fills}
        try:
            f = fill(pack, Options(size=size, topic=topic), seed, **extra)
        except GenerationError:
            failed += 1
            continue
        words = [pack.words[p.word_id] for p in f.placements]
        shares.append(f.topic_share)
        twos.append(sum(1 for p in f.placements if p.length == 2))
        off.append(sum(1 for w in words if not _usable(w, topic)))
    med = (lambda xs: statistics.median(xs) if xs else 0.0)
    return {
        "share": med(shares),
        "share_min": min(shares) if shares else 0.0,
        "two_letter": med(twos),
        "offtopic": med(off),
        "seconds": (time.perf_counter() - t0) / max(1, seeds),
        "failed": failed,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--pack", default=latest_pack_version("bs"))
    ap.add_argument("--sizes", default="small,medium")
    ap.add_argument("--topics", default="")
    ap.add_argument("--seeds", type=int, default=8)
    ap.add_argument("--fills", type=int, default=None)
    args = ap.parse_args()
    pack = load_pack_version(args.pack)
    topics = args.topics.split(",") if args.topics else [t.slug for t in pack.choosable]
    print(f"pack {pack.version}, {args.seeds} puzzles each"
          + (f", {args.fills} fills" if args.fills else ""))
    print("| topic | size | share (median) | min | 2-letter | off-topic | s/puzzle | failed |")
    print("|---|---|---|---|---|---|---|---|")
    for size in args.sizes.split(","):
        for topic in topics:
            m = measure(pack, topic, size, args.seeds, args.fills)
            print(f"| {topic} | {size} | {100 * m['share']:.0f}% | {100 * m['share_min']:.0f}% "
                  f"| {m['two_letter']:.0f} | {m['offtopic']:.0f} | {m['seconds']:.1f} | {m['failed']:.0f} |",
                  flush=True)


if __name__ == "__main__":
    main()
