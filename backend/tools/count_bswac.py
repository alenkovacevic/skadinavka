#!/usr/bin/env python3
"""Count base words in the Bosnian web corpus bsWaC 1.1 (CLARIN.SI, CC BY-SA).

Reads the vertical files (word, normalised word, lemma, MSD per line) and
writes one row per (lemma, word class):

    lemma  type  freq_pm  base_count  forms

freq_pm     occurrences of any form of the lemma per million corpus tokens
base_count  how often the lemma's own base form occurred (noun nominative,
            verb infinitive, ...); filters out lemmatiser junk
forms       the most frequent inflected forms, comma-separated

Input:   data/sources/bswac/bsWaC1.1.0*.xml.gz
Output:  data/sources/bswac/lemma_freq.tsv
"""
from __future__ import annotations

import gzip
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "tools"))

from import_lexicon import base_pos  # noqa: E402

DIR = ROOT / "data" / "sources" / "bswac"
OUT = DIR / "lemma_freq.tsv"
WORD_RE = re.compile(r"^[A-Za-zČĆŽŠĐčćžšđ]+$")
TOP_FORMS = 6


def main() -> None:
    files = sorted(DIR.glob("bsWaC1.1.0*.xml.gz"))
    if not files:
        sys.exit(f"no corpus files in {DIR.relative_to(ROOT)}")
    freq: dict = {}    # (lemma, type) -> count
    base: dict = {}    # (lemma, type) -> base form count
    pos_of: dict = {}  # (lemma, type) -> pos name
    forms: dict = {}   # (lemma, type) -> {form: count}, trimmed
    tokens = 0
    for path in files:
        t0 = time.time()
        with gzip.open(path, "rt", encoding="utf-8", errors="replace") as f:
            for line in f:
                if line[0] == "<":
                    continue
                parts = line.rstrip("\n").split("\t")
                if len(parts) < 4:
                    continue
                tokens += 1
                msd = parts[3]
                if not msd or msd[0] not in "NVARM":
                    continue
                lemma = parts[2]
                if not WORD_RE.match(lemma):
                    continue
                form = parts[1]   # normalised and lowercased by the corpus
                key = (lemma, msd[0] + ("p" if msd[:2] == "Np" else ""))
                freq[key] = freq.get(key, 0) + 1
                p = base_pos(form, lemma.lower(), msd)
                if p:
                    base[key] = base.get(key, 0) + 1
                    pos_of[key] = p
                elif form != lemma.lower():
                    d = forms.get(key)
                    if d is None:
                        d = forms[key] = {}
                    d[form] = d.get(form, 0) + 1
                    if len(d) > 4 * TOP_FORMS:
                        forms[key] = dict(sorted(d.items(), key=lambda x: -x[1])[:TOP_FORMS])
        print(f"{path.name}: {tokens:,} tokens so far, {len(freq):,} lemmas, {time.time() - t0:.0f}s", flush=True)

    per_m = 1_000_000 / max(1, tokens)
    with OUT.open("w", encoding="utf-8") as f:
        f.write(f"# bsWaC 1.1, {tokens:,} tokens\n")
        f.write("lemma\ttype\tfreq_pm\tbase_count\tpos\tforms\n")
        for key, n in sorted(freq.items(), key=lambda x: -x[1]):
            if key not in base:
                continue
            top = sorted(forms.get(key, {}).items(), key=lambda x: -x[1])[:TOP_FORMS]
            f.write(f"{key[0]}\t{key[1]}\t{n * per_m:.4f}\t{base[key]}\t{pos_of[key]}\t{','.join(w for w, _ in top)}\n")
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
