#!/usr/bin/env python3
"""Build the Bosnian answer lexicon from open sources.

A word is kept only if
  1. it is a base form in hrLex 1.3 or srLex 1.3 (CLARIN.SI, CC BY-SA 4.0):
     noun in nominative, verb infinitive, adjective masc. sg. nominative,
     adverb, or cardinal numeral; and
  2. the Bosnian Hunspell dictionary bs_BA (ebukva, LGPL) accepts it, or
     accepts most of its inflected forms (the dictionary lists "južni, južna"
     but not the short adjective "južan").
Rule 2 is what makes the list Bosnian: ekavian forms (reka), Croatian-only
words (kruh) and Serbian-only spellings (istorija) are dropped.

Frequency is the summed corpus frequency of all inflected forms of the lemma
(hrWaC/srWaC-based counts shipped with the lexicons), averaged over the two.

Input:   data/sources/{hrlex,srlex,hunspell_bs}/   (see README: "Word sources")
Output:  data/bs/lexicon.tsv

Usage:   python backend/tools/import_lexicon.py
"""
from __future__ import annotations

import collections
import gzip
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from skandi.cells import CellError, to_cells  # noqa: E402

SRC = ROOT / "data" / "sources"
OUT = ROOT / "data" / "bs" / "lexicon.tsv"
LEXICONS = {"hr": SRC / "hrlex" / "hrLex_v1.3.gz", "sr": SRC / "srlex" / "srLex_v1.3.gz"}
HUNSPELL = SRC / "hunspell_bs" / "bs_BA"

WORD_RE = re.compile(r"^[A-Za-zČĆŽŠĐčćžšđ]+$")
FOREIGN = re.compile(r"[qwxyQWXY]")
# Prefix + Ž/J where the pair is not a digraph (nad|živjeti, pod|župan, in|jekcija).
DIGRAPH_RISK = re.compile(r"^(nad|pod|od|pred|ispod|iznad)ž|^(in|kon)j", re.I)


def base_pos(form: str, lemma: str, msd: str):
    """Return a POS name if this row is the lemma's own base form, else None."""
    if form != lemma:
        return None
    t = msd[:1]
    if t == "N":
        # N c/p gender number case: nominative (singular, or plural for plurale tantum)
        if len(msd) >= 5 and msd[4] == "n":
            return "propn" if msd[1] == "p" else "noun"
        return None
    if t == "V":
        return "verb" if msd[2:3] == "n" else None          # Vmn / Van: infinitive
    if t == "A":
        return "adj" if msd[2:6] == "pmsn" else None        # positive, masc, sg, nominative
    if t == "R":
        return "adv" if msd.startswith("Rgp") else None     # positive general adverb
    if t == "M":
        return "num" if msd.startswith("Mlc") else None     # cardinal numeral in letters
    return None


TOP_FORMS = 6


def read_lexicon(path: Path):
    """Yield (lemma, pos, total frequency of all its forms, its most frequent forms)."""
    lemma_freq = collections.Counter()   # (lemma, msd type) -> summed normalised freq
    bases = {}                           # (lemma, msd type) -> pos
    forms: dict = {}                     # (lemma, msd type) -> {form: freq}, trimmed
    t0 = time.time()
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 8:
                continue
            form, lemma, msd = parts[0], parts[1], parts[2]
            if not msd or msd[0] not in "NVARM":
                continue
            key = (lemma, msd[0] + ("p" if msd[:2] == "Np" else ""))
            try:
                fq = float(parts[7])
            except ValueError:
                fq = 0.0
            lemma_freq[key] += fq
            if form != lemma and fq > 0:
                d = forms.setdefault(key, {})
                d[form] = d.get(form, 0.0) + fq
                if len(d) > 4 * TOP_FORMS:
                    keep = sorted(d.items(), key=lambda x: -x[1])[:TOP_FORMS]
                    forms[key] = dict(keep)
            pos = base_pos(form, lemma, msd)
            if pos:
                bases[key] = pos
            if n % 2_000_000 == 0:
                print(f"  {path.name}: {n:,} rows, {time.time() - t0:.0f}s", flush=True)
    for key, pos in bases.items():
        top = sorted(forms.get(key, {}).items(), key=lambda x: -x[1])[:TOP_FORMS]
        yield key[0], pos, lemma_freq[key], [f for f, _ in top]


BSWAC = SRC / "bswac" / "lemma_freq.tsv"
BSWAC_MIN_BASE = 5        # base form seen at least this often in bsWaC
BSWAC_MIN_PM = 0.05       # and the lemma at least 0.05 per million tokens (~14 hits)
PROPN_MIN_PM = 3.0        # proper nouns: only common ones (~860+ uses in bsWaC)


BSWAC_ONLY_MIN_BASE = 20  # Bosnian-corpus-only words the spell checker lacks (kahva):
BSWAC_ONLY_MIN_PM = 0.3   # accepted when this common in Bosnian text, flagged for review
EXCLUDE = ROOT / "data" / "bs" / "exclude.txt"

_FOLD = str.maketrans({"č": "c", "ć": "c", "š": "s", "ž": "z", "đ": "dj"})


def fold(word: str) -> str:
    """Spelling key that ignores diacritics and ije/je: 'dzamija' ~ 'džamija', 'uvjek' ~ 'uvijek'."""
    return word.lower().translate(_FOLD).replace("dž", "dz").replace("ije", "je")


def read_bswac():
    """Yield (lemma, pos, freq per million, base count, forms) from count_bswac.py output.

    The corpus tagger sometimes gives a word a wrong class (sokak as an adverb);
    a class is kept only if it covers at least 20% of the word's uses.
    """
    if not BSWAC.exists():
        return
    by_lemma: dict = {}
    with BSWAC.open(encoding="utf-8") as f:
        for line in f:
            if line.startswith("#") or line.startswith("lemma\t"):
                continue
            lemma, _type, pm, base_n, pos, forms = line.rstrip("\n").split("\t")
            if pos == "propn" and not lemma[0].isupper():
                continue
            by_lemma.setdefault(lemma, []).append((pos, float(pm), int(base_n), forms))
    for lemma, entries in by_lemma.items():
        top = max(pm for _, pm, _, _ in entries)
        for pos, pm, base_n, forms in entries:
            if pm >= 0.2 * top and base_n >= BSWAC_MIN_BASE and pm >= BSWAC_MIN_PM:
                yield lemma, pos, pm, base_n, [x for x in forms.split(",") if x]


def ekavian_twins(word: str, kept: set):
    """'reka' -> 'rijeka' if that is in the list: the ekavian form is dropped."""
    for i, ch in enumerate(word):
        if ch == "e":
            for rep in ("ije", "je"):
                v = word[:i] + rep + word[i + 1:]
                if v in kept:
                    return v
    return None


def main() -> None:
    try:
        from spylls.hunspell import Dictionary
    except ImportError:
        sys.exit("pip install spylls  (pure-Python Hunspell)")
    for p in list(LEXICONS.values()) + [HUNSPELL.with_suffix(".dic")]:
        if not p.exists():
            sys.exit(f"missing {p.relative_to(ROOT)} — see README 'Word sources'")
    bs = Dictionary.from_files(str(HUNSPELL))

    words: dict = {}   # lemma -> {pos, freq per source, forms}
    def entry(lemma):
        return words.setdefault(lemma, {"pos": set(), "hr": 0.0, "sr": 0.0, "bs": 0.0, "forms": set()})

    for src, path in LEXICONS.items():
        print(f"reading {path.name}")
        for lemma, pos, freq, top in read_lexicon(path):
            w = entry(lemma)
            w["pos"].add(pos)
            w[src] = max(w[src], freq)
            w["forms"].update(top)
    if BSWAC.exists():
        print(f"reading {BSWAC.name}")
        for lemma, pos, pm, base_n, top in read_bswac():
            w = entry(lemma)
            w["pos"].add(pos)
            w["bs"] = max(w["bs"], pm)
            w["bs_base"] = max(w.get("bs_base", 0), base_n)
            w["forms"].update(top)
    else:
        print(f"note: {BSWAC.relative_to(ROOT)} not found; run count_bswac.py for Bosnian frequencies")

    # hr/sr frequencies use another scale: map them onto bsWaC per-million via the median ratio.
    ratios = sorted(w["bs"] / ((w["hr"] + w["sr"]) / 2) for w in words.values()
                    if w["bs"] > 0 and (w["hr"] + w["sr"]) > 0)
    scale = ratios[len(ratios) // 2] if ratios else 1.0

    stats = collections.Counter()
    rows = []
    for lemma, w in words.items():
        stats["candidates"] += 1
        if not WORD_RE.match(lemma) or FOREIGN.search(lemma):
            stats["dropped: non-BCS letters"] += 1
            continue
        if len(lemma) > 1 and lemma.isupper():
            stats["dropped: abbreviation"] += 1
            continue
        pos = set(w["pos"])
        if lemma[0].isupper():
            pos &= {"propn"}             # capitalised adjectives/adverbs: possessives, junk
            if not pos or w["bs"] < PROPN_MIN_PM:
                stats["dropped: rare or non-noun proper name"] += 1
                continue
        try:
            cells = to_cells(lemma)
        except CellError:
            stats["dropped: non-BCS letters"] += 1
            continue
        if not 3 <= len(cells) <= 15:
            # 2-cell answers come from the hand-made filler list (data/bs/fileri.txt)
            stats["dropped: length (2-cell answers are hand-made fillers)"] += 1
            continue
        common = words.get(lemma.lower())
        is_common_word = bool(common) and (common["hr"] > 0 or common["sr"] > 0)
        if pos == {"propn"} and (any(c.isupper() for c in lemma[1:]) or is_common_word):
            stats["dropped: abbreviation or capitalised common word"] += 1
            continue
        if pos == {"adj"} and re.search(r"(ov|ev|in)$", lemma) and w["hr"] == 0 and w["sr"] == 0:
            stats["dropped: possessive of a name"] += 1
            continue
        if pos == {"propn"}:
            # The spell checker has few place names (no "Mostar"); names count as
            # Bosnian when they are common in Bosnian text.
            if w["bs"] < PROPN_MIN_PM:
                stats["dropped: rare or non-noun proper name"] += 1
                continue
            how = "proper name, Bosnian corpus"
        elif bs.lookup(lemma):
            how = "lemma"
        else:
            forms = [f for f in w["forms"] if WORD_RE.match(f)]
            ok = sum(1 for f in forms if bs.lookup(f))
            if ok >= 2 and ok >= 0.6 * len(forms):
                how = "forms"
            elif (w["hr"] == 0 and w["sr"] == 0 and w.get("bs_base", 0) >= BSWAC_ONLY_MIN_BASE
                  and w["bs"] >= BSWAC_ONLY_MIN_PM):
                how = "Bosnian corpus only, review"
            else:
                stats["dropped: not in Bosnian dictionary"] += 1
                continue
        freq = w["bs"] if w["bs"] > 0 else scale * (w["hr"] + w["sr"]) / 2
        srcs = [s for s, k in (("bsWaC", "bs"), ("hrLex", "hr"), ("srLex", "sr")) if w[k] > 0]
        rows.append([lemma, cells, sorted(pos), freq, srcs, how])

    exclude = set()
    if EXCLUDE.exists():
        exclude = {ln.strip() for ln in EXCLUDE.read_text(encoding="utf-8").splitlines()
                   if ln.strip() and not ln.startswith("#")}
    kept = {r[0] for r in rows}
    # spelling keys of the words that passed the dictionary itself
    trusted = {}
    for r in rows:
        if not r[5].startswith(("Bosnian corpus only", "proper name")):
            trusted.setdefault(fold(r[0]), r[0])
    for r in rows:   # proper names with diacritics are trusted spellings of themselves
        if r[5].startswith("proper name") and fold(r[0]) != r[0].lower():
            trusted.setdefault(fold(r[0]), r[0])
    final = []
    for r in rows:
        if r[0] in exclude:
            stats["dropped: exclude list"] += 1
            continue
        twin = ekavian_twins(r[0], kept)
        if twin:
            stats["dropped: ekavian twin of an ijekavian word"] += 1
            continue
        if r[5].startswith(("Bosnian corpus only", "proper name")):
            other = trusted.get(fold(r[0]))
            if (r[5].startswith("Bosnian corpus only") and len(r[0]) < 4) or (other and other != r[0]):
                stats["dropped: misspelling or fragment from web text"] += 1
                continue
        stats[f"kept (Bosnian dictionary: {r[5]})"] += 1
        stats["kept: Bosnian-corpus-only word" if r[4] == ["bsWaC"] else "kept: also in hrLex/srLex"] += 1
        final.append(r)
    rows = final

    rows.sort(key=lambda r: -r[3])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as f:
        f.write("answer\tlemma\tcells\tpos\tfreq_rank\tfreq_pm\tsources\tcheck_digraph\treview\n")
        for rank, (lemma, cells, pos, freq, srcs, how) in enumerate(rows, 1):
            risk = "1" if DIGRAPH_RISK.search(lemma) else ""
            # corpus-only words and corpus proper names need a human check before use
            review = "1" if how.startswith(("Bosnian corpus only", "proper name")) else ""
            f.write(f"{lemma.upper()}\t{lemma}\t{len(cells)}\t{'|'.join(pos)}\t{rank}\t{freq:.4f}\t{','.join(srcs)}\t{risk}\t{review}\n")

    print("\n" + "\n".join(f"{k:44} {v:>8,}" for k, v in sorted(stats.items())))
    by_pos = collections.Counter(p for r in rows for p in r[2])
    by_len = collections.Counter(len(r[1]) for r in rows)
    print("total:    ", f"{len(rows):,}")
    print("by POS:   ", ", ".join(f"{k} {v:,}" for k, v in by_pos.most_common()))
    print("by length:", ", ".join(f"{k}:{v:,}" for k, v in sorted(by_len.items())))
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
