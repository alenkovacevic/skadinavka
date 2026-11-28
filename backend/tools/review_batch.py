#!/usr/bin/env python3
"""Review Qwen's clues in batches: export a batch, write corrections, apply them.

  python backend/tools/review_batch.py export [--size 300] [--words data/bs/selected_topic_words.tsv]
      Takes the next words that Qwen has done (data/bs/local_clues.tsv) and that are
      not reviewed yet, writes data/bs/reviewed/batch_NNN.draft.tsv and prints a compact
      view: one line per word with its topics, the clues that passed the checks and,
      after '!', the clues the checks threw out.

  python backend/tools/review_batch.py apply NNN
      Reads data/bs/reviewed/batch_NNN.edits.txt (corrections, one per line):
          ANSWER|easy|new clue        replace or fill one level (easy, medium, hard)
          ANSWER|drop|reason          leave the word out (added to exclude.txt)
      checks every clue with the pack rules and the Bosnian spell checker, and writes
      data/bs/reviewed/batch_NNN.tsv (answer, easy, medium, hard, band, topics) with
      the approved words. A word needs at least two clues to be approved.
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "tools"))
sys.path.insert(0, str(ROOT / "backend"))

from build_pack import clue_problems  # noqa: E402
from local_clues import HUNSPELL, check  # noqa: E402

DATA = ROOT / "data" / "bs"
REVIEWED = DATA / "reviewed"
LEVELS = ("easy", "medium", "hard")


def band_of(rank: int) -> int:
    return 1 if rank <= 3000 else 2 if rank <= 10000 else 3


def reviewed_answers() -> set:
    done = set()
    for p in REVIEWED.glob("batch_*.draft.tsv"):
        done |= {r["answer"] for r in csv.DictReader(open(p, encoding="utf-8"), delimiter="\t")}
    return done


def export(size: int, words_file: str) -> None:
    order = [r for r in csv.DictReader(open(ROOT / words_file, encoding="utf-8"), delimiter="\t")]
    meta = {r["answer"]: r for r in order}
    qwen = {r["answer"]: r for r in csv.DictReader(open(DATA / "local_clues.tsv", encoding="utf-8"), delimiter="\t")}
    done = reviewed_answers()
    batch = [meta[a] for a in [r["answer"] for r in order] if a in qwen and a not in done][:size]
    if not batch:
        print("nothing new to review yet")
        return
    n = len(list(REVIEWED.glob("batch_*.draft.tsv"))) + 1
    draft = REVIEWED / f"batch_{n:03d}.draft.tsv"
    with draft.open("w", encoding="utf-8") as f:
        f.write("answer\tstatus\teasy\tmedium\thard\tband\ttopics\tnote\n")
        for m in batch:
            q = qwen[m["answer"]]
            f.write("\t".join([m["answer"], q["status"], q["easy"], q["medium"], q["hard"],
                               str(band_of(int(m["freq_rank"]))), m["topics"], q["note"]]) + "\n")
    print(f"batch {n:03d}: {len(batch)} words -> {draft.relative_to(ROOT)}")
    print("format: ANSWER [topics] e:easy | m:medium | h:hard  ! thrown out by checks")
    for m in batch:
        q = qwen[m["answer"]]
        if q["status"] == "rejected":
            print(f"{m['answer']} [{m['topics']}] QWEN REJECTED: {q['note']}")
            continue
        fails = re.sub(r" \[[^\]]*\]", "", q["note"])          # drop the reasons, keep the clue text
        line = f"{m['answer']} [{m['topics']}] e:{q['easy'] or '-'} | m:{q['medium'] or '-'} | h:{q['hard'] or '-'}"
        print(line + (f"  ! {fails}" if fails else ""))


def manual_answers() -> set:
    """Answers in the hand-written files reviewed/batch_9NN.tsv."""
    out = set()
    for p in REVIEWED.glob("batch_9[0-9][0-9].tsv"):
        for line in p.read_text(encoding="utf-8").splitlines():
            if line and not line.startswith("#") and not line.startswith("answer\t"):
                out.add(line.split("\t", 1)[0].strip().upper())
    return out


def apply(n: int) -> None:
    from spylls.hunspell import Dictionary
    bs = Dictionary.from_files(str(HUNSPELL))
    draft = REVIEWED / f"batch_{n:03d}.draft.tsv"
    edits_path = REVIEWED / f"batch_{n:03d}.edits.txt"
    rows = {r["answer"]: r for r in csv.DictReader(open(draft, encoding="utf-8"), delimiter="\t")}
    drops = {}
    problems = []
    edited = set()   # (answer, level) written by the reviewer: pack rules only, no spell check
    if edits_path.exists():
        for line in edits_path.read_text(encoding="utf-8").splitlines():
            if not line.strip() or line.startswith("#"):
                continue
            ans, what, text = (line.split("|", 2) + ["", ""])[:3]
            ans, what, text = ans.strip().upper(), what.strip().lower(), text.strip()
            if ans not in rows:
                problems.append(f"{ans}: not in this batch")
            elif what == "drop":
                drops[ans] = text
            elif what in LEVELS:
                rows[ans][what] = text
                edited.add((ans, what))
            else:
                problems.append(f"{ans}: unknown edit '{what}'")
    approved, too_few = [], []
    for ans, r in rows.items():
        if ans in drops:
            continue
        if r["status"] == "rejected" and not any(r[l] for l in LEVELS):
            drops[ans] = "Qwen rejected: " + r["note"]
            continue
        clues = {}
        for level in LEVELS:
            if r[level]:
                if (ans, level) in edited:
                    bad = [msg for _sev, msg in clue_problems(ans, r[level])]
                else:
                    bad = check(ans, r[level], bs)
                if bad:
                    problems.append(f"{ans} {level}: '{r[level]}' -> {'; '.join(bad)}")
                else:
                    clues[level] = r[level]
        if len(clues) >= 2:
            approved.append((ans, clues, r["band"], r["topics"]))
        else:
            too_few.append(ans)
    out = REVIEWED / f"batch_{n:03d}.tsv"
    with out.open("w", encoding="utf-8") as f:
        f.write(f"# reviewed batch {n:03d}: Qwen 3.6 clues, checked and corrected by Claude\n")
        f.write("answer\teasy\tmedium\thard\tband\ttopics\n")
        for ans, c, band, topics in approved:
            f.write(f"{ans}\t{c.get('easy', '')}\t{c.get('medium', '')}\t{c.get('hard', '')}\t{band}\t{topics}\n")
    if not edits_path.exists():
        print(f"no corrections file {edits_path.name}: nothing applied")
        out.unlink()
        return
    # replace this batch's block in exclude.txt, so a re-run never adds duplicates
    ex = DATA / "exclude.txt"
    lines = ex.read_text(encoding="utf-8").splitlines() if ex.exists() else []
    head = f"# dropped in review batch {n:03d}"
    if head in lines:
        i = lines.index(head)
        j = next((k for k in range(i + 1, len(lines)) if lines[k].startswith("#")), len(lines))
        lines = lines[:i] + lines[j:]
    # words re-added by hand in reviewed/batch_9NN.tsv (rescues, Bosnian replacements) stay allowed
    kept = manual_answers()
    blocked = [a for a in drops if a not in kept]
    if blocked:
        lines += [head] + [a.lower() for a in blocked]
    ex.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"approved {len(approved)}, dropped {len(drops)}, too few clues {len(too_few)}: {', '.join(too_few) or '-'}")
    for p in problems:
        print("  problem:", p)
    print(f"-> {out.relative_to(ROOT)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("export")
    e.add_argument("--size", type=int, default=300)
    e.add_argument("--words", default="data/bs/selected_topic_words.tsv")
    a = sub.add_parser("apply")
    a.add_argument("n", type=int)
    args = ap.parse_args()
    export(args.size, args.words) if args.cmd == "export" else apply(args.n)
