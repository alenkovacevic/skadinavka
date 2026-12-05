#!/usr/bin/env python3
"""Hand review of long words (spec docs/superpowers/specs/2026-12-02-longer-answers-design.md, part 4).

Input: one line per word from data/bs/long_candidates.tsv
    ANSWER|easy|medium|hard[|topics]     keep (2+ clues; empty level allowed)
    ANSWER|drop|reason                    leave out (added to exclude.txt)
Every clue is checked with the pack rules and the Bosnian spell checker.

  python backend/tools/hand_review.py review.txt 906            check only
  python backend/tools/hand_review.py review.txt 906 --write    write data/bs/reviewed/batch_906.tsv
"""
import csv, sys, argparse
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'backend'/'tools')); sys.path.insert(0, str(ROOT/'backend'))
from local_clues import HUNSPELL, check
from spylls.hunspell import Dictionary
ap = argparse.ArgumentParser(); ap.add_argument('file'); ap.add_argument('batch'); ap.add_argument('--write', action='store_true')
ap.add_argument('--candidates', default='long_candidates.tsv', help='candidate list in data/bs (e.g. scraped_candidates.tsv)')
ap.add_argument('--avoid', help="TSV with a 'clue' column: other puzzles' clues that ours must not repeat word for word")
a = ap.parse_args()
D = ROOT/'data'/'bs'


def norm(s: str) -> str:
    return ' '.join(''.join(ch if ch.isalnum() else ' ' for ch in s.lower()).split())


avoid = set()
if a.avoid:
    for row in csv.DictReader(open(a.avoid, encoding='utf-8'), delimiter='\t', quoting=csv.QUOTE_NONE):
        avoid.add(norm(row['clue']))
cand = {}
for line in open(D/a.candidates, encoding='utf-8'):
    if line.startswith('#') or line.startswith('answer\t'): continue
    r = line.rstrip('\n').split('\t'); cand[r[0]] = r
bs = Dictionary.from_files(str(HUNSPELL))
keep, drop, bad = [], [], 0
seen = set()
for n, line in enumerate(open(a.file, encoding='utf-8'), 1):
    line = line.rstrip('\n')
    if not line.strip(): continue
    p = line.split('|'); ans = ' '.join(p[0].split())  # RADOVATI SE: two words, one entry
    key = ans.replace(' ', '')
    if ans in seen: print(f'{n}: {ans} duplicate'); bad += 1; continue
    seen.add(ans)
    if key not in cand: print(f'{n}: {ans} not a candidate'); bad += 1; continue
    if p[1] == 'drop': drop.append((ans, p[2] if len(p) > 2 else '')); continue
    clues = [c.strip() for c in p[1:4]] + [''] * (3 - len(p[1:4]))
    topics = p[4].strip() if len(p) > 4 and p[4].strip() else cand[key][5]
    for lvl, c in zip(('easy', 'medium', 'hard'), clues):
        if not c: continue
        probs = check(ans, c, bs)
        if '?' in c: probs.append('question mark')
        if norm(c) in avoid: probs.append('same as a clue in --avoid')
        if probs: print(f'{n}: {ans} {lvl} "{c}": {"; ".join(probs)}'); bad += 1
    if sum(1 for c in clues if c) < 2: print(f'{n}: {ans} fewer than 2 clues'); bad += 1
    keep.append((ans, clues, cand[key][4], topics))
print(f'keep {len(keep)}, drop {len(drop)}, problems {bad}')
if a.write:
    if bad: sys.exit('fix problems first')
    out = D/'reviewed'/f'batch_{a.batch}.tsv'
    with open(out, 'w', encoding='utf-8') as f:
        f.write(f'# Words from {a.candidates} (spec 2026-12-02 part 4), reviewed and clued by Claude\n')
        f.write('answer\teasy\tmedium\thard\tband\ttopics\n')
        for ans, c, band, t in keep: f.write('\t'.join([ans, *c, band, t]) + '\n')
    if drop:
        with open(D/'exclude.txt', 'a', encoding='utf-8') as f:
            f.write(f'# long words batch {a.batch} (Claude 2026-12-02): ' + '; '.join(f'{x} {r}' for x, r in drop) + '\n')
            for x, _ in drop: f.write(x.replace(' ', '').lower() + '\n')
    print('wrote', out)
