#!/usr/bin/env python3
"""Merge the clue-sample batches and run the automatic clue checks.

Input:  data/bs/clue_sample/clues_*.txt   (n;ANSWER;status;easy;medium;hard)
Output: data/bs/clue_sample/clues.json     (one record per word, with check results)
"""
from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "tools"))

from build_pack import clue_problems  # noqa: E402  (same rules as the pack builder)

DIR = ROOT / "data" / "bs" / "clue_sample"


def main() -> None:
    records = []
    for path in sorted(DIR.glob("clues_*.txt")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip() or line.startswith("#"):
                continue
            n, answer, status, *clues = line.split(";")
            rec = {"n": int(n), "answer": answer, "status": status, "clues": {}, "problems": []}
            if status == "ok":
                for level, text in zip(("easy", "medium", "hard"), clues):
                    rec["clues"][level] = text
                    for sev, msg in clue_problems(answer, text):
                        rec["problems"].append({"level": level, "severity": sev, "message": msg})
            records.append(rec)
    records.sort(key=lambda r: r["n"])
    (DIR / "clues.json").write_text(json.dumps(records, ensure_ascii=False, indent=1), encoding="utf-8")

    by_status = collections.Counter(r["status"] for r in records)
    ok = [r for r in records if r["status"] == "ok"]
    n_clues = sum(len(r["clues"]) for r in ok)
    probs = [p for r in ok for p in r["problems"]]
    lengths = [len(t) for r in ok for t in r["clues"].values()]
    print(f"words: {len(records)}  by status: {dict(by_status)}")
    print(f"clues: {n_clues}, avg length {sum(lengths) / len(lengths):.1f} chars, max {max(lengths)}")
    print(f"automatic check problems: {len(probs)} "
          f"({sum(p['severity'] == 'error' for p in probs)} errors, {sum(p['severity'] == 'warn' for p in probs)} warnings)")
    for r in ok:
        for p in r["problems"]:
            print(f"  {r['n']:>3} {r['answer']:<14} {p['level']:<6} {p['severity']}: {p['message']}  | {r['clues'][p['level']]}")


if __name__ == "__main__":
    main()
