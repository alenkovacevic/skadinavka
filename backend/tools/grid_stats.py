#!/usr/bin/env python3
"""Measure what generated grids look like (spec 2026-12-03 adaptive generator).

For each size and topic, fill grids with seeds 0..N-1 and report, averaged over the
grids that filled:
  clue%     clue cells among the cells inside the frame
  avg       average answer length
  2-3%      answers of 2 or 3 letters
  7+%       answers of 7 or more letters
  topic%    answers from the puzzle's topic
  two       2-letter answers per grid
  filler%   fillers (abbreviations, symbols)
  splits    clue cells the adaptive filler added
  filled / failed, mean and 90th-percentile seconds per grid

Usage: python backend/tools/grid_stats.py [--pack bs-6] [--sizes small,medium,large]
                                          [--topics none,bih] [--seeds 30]
                                          [--difficulty medium] [--fills N]
"""
from __future__ import annotations

import argparse
import statistics
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from skandi.generator import SIZES, TITLE_AREA, GenerationError, Layout, Options, fill  # noqa: E402
from skandi.pack import Pack, latest_pack_version, load_pack_version  # noqa: E402


def measure(pack: Pack, size: str, seeds: int, topic: Optional[str] = None,
            difficulty: str = "medium", fills: Optional[int] = None) -> Dict[str, float]:
    W, H = SIZES[size]
    inner = Layout(W, H, TITLE_AREA[size]).order
    words = {w.id: w for w in pack.words}
    per: Dict[str, List[float]] = {k: [] for k in (
        "inner_clue_share", "avg_len", "two_three_share", "seven_plus_share", "topic_share",
        "two_letter", "filler_share", "splits")}
    times: List[float] = []
    failed = 0
    for seed in range(seeds):
        extra = {} if fills is None else {"fills": fills}
        t0 = time.perf_counter()
        try:
            f = fill(pack, Options(size=size, topic=topic, difficulty=difficulty), seed, **extra)
        except GenerationError:
            failed += 1
            continue
        times.append(time.perf_counter() - t0)
        lens = [p.length for p in f.placements]
        n = len(lens)
        per["inner_clue_share"].append(sum(f.grid[i // W][i % W] == "#" for i in inner) / len(inner))
        per["avg_len"].append(sum(lens) / n)
        per["two_three_share"].append(sum(l <= 3 for l in lens) / n)
        per["seven_plus_share"].append(sum(l >= 7 for l in lens) / n)
        per["topic_share"].append(f.topic_share)
        per["two_letter"].append(sum(l == 2 for l in lens))
        per["filler_share"].append(sum(words[p.word_id].filler for p in f.placements) / n)
        per["splits"].append(f.stats.get("splits", 0))
    out: Dict[str, float] = {k: (statistics.mean(v) if v else 0.0) for k, v in per.items()}
    times.sort()
    out.update(filled=len(times), failed=failed,
               mean_s=statistics.mean(times) if times else 0.0,
               p90_s=times[min(len(times) - 1, int(0.9 * len(times)))] if times else 0.0)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pack")
    ap.add_argument("--sizes", default="small,medium,large")
    ap.add_argument("--topics", default="none")
    ap.add_argument("--seeds", type=int, default=30)
    ap.add_argument("--difficulty", default="medium")
    ap.add_argument("--fills", type=int)
    a = ap.parse_args()
    pack = load_pack_version(a.pack or latest_pack_version("bs"))
    print(f"pack {pack.version}, {a.seeds} seeds, {a.difficulty}" + (f", fills {a.fills}" if a.fills else ""))
    print(f"{'size':7} {'topic':11} {'clue%':>5} {'avg':>5} {'2-3%':>5} {'7+%':>4} {'topic%':>6} "
          f"{'two':>4} {'filler%':>7} {'splits':>6} {'filled':>6} {'failed':>6} {'mean_s':>6} {'p90_s':>6}")
    for size in a.sizes.split(","):
        for t in a.topics.split(","):
            topic = None if t == "none" else t
            m = measure(pack, size, a.seeds, topic, a.difficulty, a.fills)
            pct = lambda k: f"{100 * m[k]:.0f}"  # noqa: E731
            print(f"{size:7} {t:11} {pct('inner_clue_share'):>5} {m['avg_len']:5.2f} "
                  f"{pct('two_three_share'):>5} {pct('seven_plus_share'):>4} {pct('topic_share'):>6} "
                  f"{m['two_letter']:4.1f} {pct('filler_share'):>7} {m['splits']:6.1f} "
                  f"{m['filled']:6d} {m['failed']:6d} {m['mean_s']:6.2f} {m['p90_s']:6.2f}")


if __name__ == "__main__":
    main()
