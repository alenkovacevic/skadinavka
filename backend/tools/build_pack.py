#!/usr/bin/env python3
"""Build a versioned dictionary pack from data/<lang>/*.txt.

Each .txt file is one category (file name = category slug in topics.json); the pack's
puzzle themes are groups of categories ("includes"). Two files are special:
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

from skandi.cells import CellError, display, normalise, to_cells, word_breaks  # noqa: E402
from verify_people import person_problems, read_lines  # noqa: E402

MAX_CELLS = 15
MAX_CLUE = 40
SPECIAL = {"opce", "fileri"}


PREFIXES = ("PRED", "NAD", "POD", "RAZ", "RAS", "PRE", "PRO", "PRI", "IZ", "IS", "OD", "OT", "NA", "PO",
            "ZA", "DO", "OB", "UZ", "US", "SA", "U", "O", "S")


def _stems(word: str) -> list:
    """The word, plus the word without each prefix it starts with (if 4+ letters remain)."""
    out = [word]
    for p in PREFIXES:
        if word.startswith(p) and len(word) - len(p) >= 4:
            out.append(word[len(p):])
    return out


def _shared_prefix(a: str, b: str) -> int:
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n


def clue_problems(answer: str, clue: str, name: bool = False) -> list:
    """Spec rule: the clue must not contain the answer or a word from the same root.
    A person's full name (`name`) may keep its own accents: Ferran Adrià, Luís Figo.
    A several-word answer (RADOVATI SE) is checked word by word."""
    if " " in answer and not name:
        out = clue_problems(answer.replace(" ", ""), clue)  # length and characters, once
        out = [p for p in out if "root" not in p[1] and "contains" not in p[1]]
        for part in answer.split():
            out += [p for p in clue_problems(part, clue) if "root" in p[1] or "contains" in p[1]]
        return out
    out = []
    if len(clue) > MAX_CLUE:
        out.append(("error", f"clue is {len(clue)} chars (max {MAX_CLUE})"))
    plain = normalise(clue)
    words = re.findall(r"[A-ZČĆŽŠĐ]+", plain)
    if len(answer) >= 3 and answer in words:
        out.append(("error", "clue contains the answer"))
    elif len(answer) >= 4:
        # same root ~ a long enough shared start, also after a prefix (ZA-ŠTITA / ŠTIT, PO-GLED / GLEDANJE):
        # 3 letters for short stems (JAVAN / JAVNO), else 4
        hit = None
        for a_stem in _stems(answer):
            need = max(3, min(4, len(a_stem) - 2))
            for w in words:
                if len(w) >= 3 and any(_shared_prefix(w_stem, a_stem) >= need for w_stem in _stems(w)):
                    hit = (w, a_stem[:need])
                    break
            if hit:
                break
        if hit:
            out.append(("warn", f"clue word {hit[0]} shares the root {hit[1]}"))
    allowed = "\u00C0-\u00FF\u0100-\u017F" if name else "čćžšđČĆŽŠĐöüäéá"
    if re.search(rf"[^\x00-\x7F{allowed}–—…]", clue):
        out.append(("error", "clue has characters outside the BCS Latin alphabet"))
    return out


def _add_clue(e: dict, clue: str, bind: Optional[str]) -> bool:
    """Add a clue with its topic binding (None: usable in any puzzle). The same clue
    given unbound anywhere stays unbound. False if it is bound to two different topics."""
    if clue in e["clues"]:
        i = e["clues"].index(clue)
        old = e["clue_topics"][i]
        if old is None or bind is None or old == bind:
            e["clue_topics"][i] = None if (old is None or bind is None) else old
            return True
        return False
    e["clues"].append(clue)
    e["clue_topics"].append(bind)
    return True


def apply_topic_tags(entries: dict, tags: list, topic_slugs: set) -> list:
    """Add topics to words already in the pack (topic_tags.tsv: answer, topic) when an
    existing clue fits the topic. Returns error messages."""
    by_answer = {e["answer"]: e for e in entries.values()}
    errors = []
    for answer, topic in tags:
        if topic not in topic_slugs:
            errors.append(f"topic_tags.tsv: {answer} — no topic '{topic}' in topics.json")
        elif answer not in by_answer:
            errors.append(f"topic_tags.tsv: {answer} is not in the pack")
        else:
            by_answer[answer]["topics"].add(topic)
    return errors


def build(lang: str, version: Optional[int], strict: bool) -> Path:
    src = ROOT / "data" / lang
    meta = json.loads((src / "topics.json").read_text(encoding="utf-8"))
    # Source files are tagged with categories; puzzles offer themes, each the union of
    # the categories it includes (a category in no theme only shows in general puzzles).
    topic_slugs = {t["slug"] for t in meta["categories"]}
    theme_of = {}
    for th in meta["topics"]:
        for c in th["includes"]:
            if c not in topic_slugs:
                sys.exit(f"topics.json: theme {th['slug']} includes unknown category '{c}'")
            if c in theme_of:
                sys.exit(f"topics.json: category '{c}' is in two themes")
            theme_of[c] = th["slug"]
    entries: dict = {}
    errors, warnings = [], []

    excluded = set()
    if (src / "exclude.txt").exists():
        excluded = {display(ln) for ln in (src / "exclude.txt").read_text(encoding="utf-8").splitlines()
                    if ln.strip() and not ln.startswith("#")}

    for path in sorted(src.glob("*.txt")):
        slug = path.stem
        if slug == "exclude":
            continue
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
            bind = parts[3] if len(parts) > 3 and parts[3] else None
            if bind and not filler:
                errors.append(f"{where}: a topic field is only allowed in fileri.txt")
                continue
            if bind and bind not in topic_slugs:
                errors.append(f"{where}: no topic '{bind}' in topics.json")
                continue
            try:
                cells = to_cells(raw)
            except CellError as e:
                errors.append(f"{where}: {e}")
                continue
            # one-letter answers (Rimski broj pet → V) only as fillers: low weight, capped
            if not (1 if filler else 2) <= len(cells) <= MAX_CELLS:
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
                                         "band": band, "clues": [], "clue_topics": [], "filler": True})
            e.setdefault("spellings", set()).add(answer)
            for t in (topic, bind):
                if t:
                    e["topics"].add(t)
            e["filler"] = e["filler"] and filler
            e["band"] = min(e["band"], band)
            if not _add_clue(e, clue, bind):
                errors.append(f"{where}: {answer} — the same clue is bound to two topics")

    # People per topic (ljudi/<topic>.txt): initials and names, every clue bound to the topic.
    for row in read_lines(root=src / "ljudi"):
        where, slug = row["where"], row["topic"]
        if slug not in topic_slugs:
            errors.append(f"ljudi/{where}: no topic '{slug}' in topics.json")
            continue
        try:
            cells = to_cells(row["answer"])
        except CellError as e:
            errors.append(f"ljudi/{where}: {e}")
            continue
        answer, clue = display(row["answer"]), row["clue"]
        problems = [("error", m) for m in person_problems(cells, clue, row["title"])]
        is_name = len(cells) == 2
        problems += clue_problems(answer, clue, name=is_name) if clue else [("error", "no clue")]
        for level, msg in problems:
            (errors if level == "error" else warnings).append(f"ljudi/{where}: {answer} — {msg}")
        if any(level == "error" for level, _ in problems):
            continue
        band = int(row["band"]) if row["band"] else 1
        e = entries.setdefault(tuple(cells), {"answer": answer, "cells": cells, "topics": set(),
                                              "band": band, "clues": [], "clue_topics": [],
                                              "filler": False})
        e.setdefault("spellings", set()).add(answer)
        e["topics"].add(slug)
        e["filler"] = False
        e["band"] = min(e["band"], band)
        if not _add_clue(e, clue, slug):
            # A person in two topics (Darwin: nauka and priroda) keeps the same name as
            # the clue, once per topic.
            e["clues"].append(clue)
            e["clue_topics"].append(slug)

    # Lexicon words with one clue per difficulty (answer, easy, medium, hard, band[, topics]):
    # the AI sample (lexicon_clues.tsv) and the reviewed batches (reviewed/batch_NNN.tsv).
    leveled_files = [src / "lexicon_clues.tsv"] + sorted((src / "reviewed").glob("batch_[0-9][0-9][0-9].tsv"))
    for leveled in [f for f in leveled_files if f.exists()]:
        for n, line in enumerate(leveled.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip() or line.startswith("#") or line.startswith("answer\t"):
                continue
            where = f"{leveled.name}:{n}"
            parts = line.split("\t")
            if len(parts) < 5:
                errors.append(f"{where}: expected answer, easy, medium, hard, band")
                continue
            raw, band = parts[0].strip(), int(parts[4] or 3)
            try:
                cells = to_cells(raw)
            except CellError as e:
                errors.append(f"{where}: {e}")
                continue
            if not 2 <= len(cells) <= MAX_CELLS:
                errors.append(f"{where}: {raw} has {len(cells)} cells")
                continue
            answer = display(raw)
            good = {}
            for level, clue in zip(("easy", "medium", "hard"), parts[1:4]):
                clue = clue.strip()
                if not clue:
                    continue
                problems = clue_problems(answer, clue)
                for sev, msg in problems:
                    (errors if sev == "error" else warnings).append(f"{where}: {answer} ({level}) — {msg}")
                if not any(sev == "error" for sev, _ in problems):
                    good[level] = clue
            if not good:
                continue
            e = entries.setdefault(tuple(cells), {"answer": answer, "cells": cells, "topics": set(),
                                                   "band": band, "clues": [], "clue_topics": [],
                                                   "filler": False})
            e.setdefault("spellings", set()).add(answer)
            e["filler"] = False
            e["band"] = min(e["band"], band)
            if len(parts) > 5:
                e["topics"] |= {t for t in parts[5].strip().split(",") if t in topic_slugs}
            levels = e.setdefault("levels", {})
            for level, clue in good.items():
                levels.setdefault(level, [])
                if clue not in levels[level]:
                    levels[level].append(clue)
                _add_clue(e, clue, None)

    tags_path = src / "topic_tags.tsv"
    if tags_path.exists():
        rows = [ln.split("\t") for ln in tags_path.read_text(encoding="utf-8").splitlines()
                if ln.strip() and not ln.startswith("#") and not ln.startswith("answer\t")]
        errors += apply_topic_tags(entries, [(r[0].strip(), r[1].strip()) for r in rows if len(r) > 1],
                                   topic_slugs)

    for msg in warnings:
        print("warn ", msg)
    for msg in errors:
        print("error", msg)
    if errors and strict:
        sys.exit(f"{len(errors)} errors; pack not written")

    for e in entries.values():  # a spaced spelling (RADOVATI SE) wins over one written together
        e["answer"] = next((a for a in e.get("spellings", ()) if " " in a), e["answer"])
    blocked = [k for k, e in entries.items() if e["answer"].replace(" ", "") in excluded]
    for k in blocked:
        del entries[k]
    if blocked:
        print(f"skipped {len(blocked)} words from exclude.txt")

    words = []
    for i, e in enumerate(sorted(entries.values(), key=lambda e: e["answer"])):
        # Bound clues move from category to theme (a category without a theme keeps its
        # slug: general puzzles only). A person listed in two categories of one theme
        # (Darwin: nauka, priroda) would get the same clue twice; keep it once.
        pairs = list(dict.fromkeys((c, theme_of.get(t, t) if t else None)
                                   for c, t in zip(e["clues"], e["clue_topics"])))
        words.append({
            "id": i,
            "answer": e["answer"],
            "cells": e["cells"],
            "topics": sorted({theme_of[t] for t in e["topics"] if t in theme_of}),
            "band": e["band"],
            "clues": [c for c, _ in pairs],
            "filler": e["filler"],
            **({"breaks": word_breaks(e["answer"])} if " " in e["answer"] else {}),
            **({"clue_topics": [t for _, t in pairs]} if any(t for _, t in pairs) else {}),
            **({"clues_by_level": e["levels"]} if e.get("levels") else {}),
        })

    out_dir = ROOT / "backend" / "packs"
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

    by_topic = {t["slug"]: 0 for t in meta["topics"]}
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
