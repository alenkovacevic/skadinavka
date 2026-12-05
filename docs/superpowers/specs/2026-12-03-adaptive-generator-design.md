# Adaptive word-level generator — design

Date: 2026-12-03 · Status: approved by the user on 2026-12-03 · Plan: [2026-12-03-adaptive-generator.md](../plans/2026-12-03-adaptive-generator.md)

Replaces part 3 ("lower clue density") of
[2026-12-02-longer-answers-design.md](2026-12-02-longer-answers-design.md). Parts 1 (one-letter
answers), 2 (grey cells) and 4 (long-word review) stay; this doc says where they plug in.

## Why

Our grids look busy next to a typical newspaper križaljka: too many clue cells and short answers.
Checkpoint 1 of the earlier spec showed the cause is the generator, not the settings.
`skandi/generator.py` fills cell by cell, row by row, looks one row ahead and puts a clue
cell wherever a letter can't continue a word both ways. Lowering `TARGET_CLUE_DENSITY`
from 0.25 to 0.12 left inner clue cells at 19–24 %. Adding 964 long words moved 7+ letter
answers only from 7 % to 10 %.

A throwaway spike (scratchpad, 2026-12-03, pack after batches 904–907, medium difficulty)
compared three ways to fill:

| | clue cells inside the frame | filled | avg answer | 2–3 letters | 7+ letters | time |
|---|---|---|---|---|---|---|
| today, small / medium | 20 % / 23 % | all | 3.7 | 52–56 % | 6–10 % | 0.5–3 s |
| fixed random layout at 13 %, word fill | 13 % | small 1/10, medium 0/10 | 4.5 | 37 % | 22 % | — |
| same, 10× search budget | 13 % | small 1/6, medium 0/6 | | | | ~10 s per failure |
| **adaptive** (start at 8 %, split where stuck), small / medium | **16 % / 19 %** (best 12 % / 16 %) | **10/10, 10/10** | 4.1 / 4.0 | 48 % / 51 % | 15 % / 11 % | 4 s / 6 s |

The reference template puts 86 of its 90 letters in both an across and a down answer, so
it doesn't reach 10 % by leaving letters unchecked. It gets there with a much bigger
vocabulary (plurals, verb forms, names). With our ~7,400 words a fixed sparse layout is
usually unfillable, so the layout has to bend to the words.

## Goals

First version (v1), measured with `tools/grid_stats.py` on 30 seeds per size, medium
difficulty, general and topic puzzles:

- medium: inner clue cells ≤ 17 % on average (today ~23 %), average answer ≥ 4.2
  (today 3.7), 7+ letter answers ≥ 12 % (today ~10 % with the new words)
- small: inner clue cells ≤ 15 % (today 20 %)
- every seed fills (today: every seed fills), large included
- topic share of topic puzzles no worse than today
- bank generation ≤ 10 s per medium puzzle; live generation ≤ 5 s for nine in ten medium
  puzzles (today ~2 s; most requests come from the bank)

Later, with more words from part 4 and parts 1–2: the original targets (medium ≈ 15 % clue
cells, average answer ≥ 4.5, 2–3 letters ≤ 35 %, 7+ ≥ 15 %).

## Non-goals

- The reference's fixed 11×11 template, or a library of fixed layouts.
- Reaching the reference's 10 % clue cells; that needs a far bigger word list than we have.
- Changing the puzzle JSON, the web player, print, or how clues are picked and shown.

## Anti-goals (a failure even if the numbers improve)

- Losing determinism: pack + seed + options must still give the same grid. No wall-clock
  limits inside the search.
- Grids that all look alike, or clue cells in visible stripes or clumps.
- Topic puzzles with fewer on-topic words than today.
- More repeated short answers across puzzles.
- Breaking existing puzzle links.

## Constraints

- Grid rules stay exactly as `skandi/validate.py` checks them today: every letter is in at
  least one word of 2+ letters; every inner clue cell starts at least one word; frame cells
  that start nothing are blank; no word twice; every word is in the pack; the title area is
  untouched; digraphs (LJ, NJ, DŽ) are one cell.
- `fill()` keeps its signature and returns the same `Fill`. `extract_placements`,
  `puzzle.py`, the bank, the pool, special editions and the API don't change.
- Word weights still come from `pack.word_weights` (difficulty bands, topic boost, filler
  weight, short-word weight, special-edition boost).
- The 2-letter cap (`max_two_letters`) still holds. Fillers stay limited the way they are today: by their lower weight (`FILLER_WEIGHT`) and the filler term in `_score` (there is no hard cap).
- Python only, no new dependencies; it runs on Vercel serverless (sync mode) and in the
  bank's worker processes.

## Approaches considered

1. **Adaptive word-level fill** (chosen by the user on 2026-12-03). Start from a sparse
   layout, fill whole words, and add a clue cell where the fill runs dry. It's the only
   option that filled every grid in the spike, and every improvement to the word list turns
   directly into fewer clue cells.
2. **Fixed layouts filled word by word.** Most predictable look, closest to the reference. But random
   13 % layouts almost never fill with our words, even with 10× the search; we'd need to
   search out fillable layouts ahead of time, and grids would start to look alike.
3. **Tune the current cell-by-cell filler.** Measured on 2026-12-03: lowering the density
   target changes nothing.

## Design

### 1. Benchmark first: `backend/tools/grid_stats.py`

Built before the generator changes, run on today's generator to get the baseline:

- N seeds per size (default 30), chosen difficulty, general and/or per-topic, any pack.
- Reports: inner clue cell %, average answer length, length histogram, 2–3 and 7+ shares,
  topic share, filler and 2-letter counts, fill success rate, mean and 90th-percentile
  time, splits used (new generator).
- Same numbers as the tables above, so every later change is judged the same way.

### 2. Start layout

- Frame, title area and `Layout` stay as today.
- Place `START_DENSITY` (≈ 8 %) of the inner cells as clue cells, spread so no row or
  column gets two before every row and column has one (soft, like the spike's
  `make_pattern`).
- Reject and redraw (seeded) until the layout passes the grid rules and no run is longer
  than `MAX_RUN` (the longest length the pack supplies well, ≈ 11).

### 3. Word-level fill

- **Slots:** every horizontal or vertical run of 2+ letter cells. A run of 1 is a letter
  covered by the other direction only.
- **Domains:** per word length, a bitset over the pack's words (Python ints). Index
  `(length, position, letter) → bitset`, built once per trie (pack, topic, difficulty) and
  cached like `trie_for`.
- **Order:** most-constrained slot first (fewest candidate words). Candidates are drawn by
  weight with the same seeded weighted-random key the current filler uses
  (`rng.random() ** (1 / weight)`), capped per slot.
- **Propagation:** after placing a word, cut the domains of the slots it crosses; an empty
  domain is a dead end. No word twice; the 2-letter cap counts as it goes.
- **Budget:** counted in nodes, never in seconds.

### 4. Splitting where it runs dry

- During a failed fill, count per slot how often its domain was emptied.
- Take the slot that ran dry most and add one clue cell inside it, at a position the grid
  rules allow. Prefer positions that leave pieces of well-supplied lengths (many words of
  that length in the domain), and avoid making 2-letter pieces while the cap is near.
- Fill again from scratch with the next seeded RNG draw. A later improvement (left to the
  builder) may keep the words that the split doesn't touch.
- Stop after `MAX_SPLITS`; then start over from a fresh start layout. After a fixed number
  of start layouts, raise `GenerationError` as today.

### 5. Choosing among complete fills

- Like today, compare several complete fills (`SEARCH[size]["fills"]`; the bank's
  `BANK_FILLS` uses more) and keep the best.
- `_score` keeps the topic, 2-letter and filler terms and adds two: fewer clue cells and a
  longer average answer score higher.

### 6. Compatibility

- The new generator ships together with a new pack version (bs-7, with batches 904+).
  Pack + seed then still gives one grid, because no pack is ever generated by both
  generators.
- Puzzles already in the database are stored whole and keep working by their code.
- The old filler is removed, not kept behind a flag; it stays in git history.

### 7. Where parts 1, 2 and 4 plug in

- **Part 1 (one-letter answers):** a split may leave a 1-letter run next to a clue cell; with
  one-letter entries in the pack it becomes a clued answer (domain = letters with an entry,
  not used yet, under the per-puzzle cap). It makes splits cheaper, so fewer are needed.
- **Part 2 (grey cells):** where a split would leave a clue cell that starts no word, a grey
  cell may take its place, under the cap in that spec.
- **Part 4 (long words):** keep reviewing batches; the benchmark shows which word lengths
  run dry most often, so the next batches can pick those lengths first.
- **Plurals:** the user allowed nominative plurals as answers (2026-12-03). In the spike
  they helped small grids a little (18 % → 16 %) and medium within noise. Plurals need
  their own clues written in the plural, so they come as reviewed batches after v1, if
  the benchmark shows a need.

## Testing

- The existing tests must keep passing: grid rules for every size and topic, same seed
  gives the same puzzle, solution words, fixed special-edition solutions, topic rules,
  2-letter cap, bank and API.
- New tests: a split never breaks the grid rules; a fill with an impossible start layout
  recovers by splitting; the benchmark tool runs on a tiny pack.
- Acceptance: the v1 goals above, measured with `grid_stats.py` and recorded in this doc.

## My calls (please check)

- v1 goals at 17 % / 15 % clue cells rather than the earlier 15 %: the spike's average was
  19 % / 16 %, and its best grids were 16 % / 12 %.
- Live generation may get slower (≤ 5 s for nine in ten medium puzzles, from ~2 s), since
  most requests are served from the bank.
- Plurals wait until after v1 and come with their own reviewed clues.
- The old filler is replaced, not kept behind a switch.
- Clue cells are spread softly over rows and columns, not one per row and column like the reference.

## Left to the builder

- Data structures, exact budgets, `START_DENSITY`, `MAX_RUN`, `MAX_SPLITS`, the split scoring
  and the new `_score` weights, tuned with the benchmark.
- Whether to keep unaffected words after a split instead of refilling from scratch.
- Speed work if live generation misses 5 s (incremental refill, smaller candidate caps).

## Baseline (old generator)

Measured 2026-12-03 with `tools/grid_stats.py` on a strict dry-run pack (batches 904–907
included, 7,355 words), 30 seeds per row, medium difficulty, old cell-by-cell filler.
"clue%" counts clue cells among the cells inside the frame (title area excluded), so it
reads a little lower than the scratch measurement in "Why" (medium 21 % here, ~23 % there).

```
pack bs-999, 30 seeds, medium
size    topic       clue%   avg  2-3%  7+% topic%  two filler% splits filled failed mean_s  p90_s
small   none           20  3.73    53    8      0  8.3      11    0.0     30      0   1.82   4.02
small   bih            20  3.75    52    8     27  7.3       9    0.0     30      0   0.77   1.44
small   sport          21  3.69    53    6     33  7.5       9    0.0     30      0   0.81   1.33
small   muzika         20  3.78    51    7     29  7.3      12    0.0     30      0   0.92   1.56
medium  none           21  3.70    54    8      0 13.0      14    0.0     30      0   0.58   1.32
medium  bih            21  3.65    55    6     24 11.6      11    0.0     30      0   0.88   2.03
medium  sport          20  3.78    50    7     28 10.7      10    0.0     30      0   0.90   2.26
medium  muzika         21  3.69    53    6     29 11.4      11    0.0     30      0   1.01   1.85
large   none           22  3.66    56    9      0 22.3      16    0.0     30      0   0.84   1.46
large   bih            22  3.71    55    9     23 18.9      11    0.0     30      0   1.07   3.10
large   sport          22  3.81    50    9     28 17.3      11    0.0     30      0   1.70   5.70
large   muzika         22  3.72    54    8     28 18.4      12    0.0     30      0   2.75   7.04
```

## Acceptance (v1)

Measured 2026-12-04 with `tools/grid_stats.py` on pack bs-7 (7,355 words), 30 seeds per row,
medium difficulty, new adaptive filler with `SEARCH` fills small 3 / medium 3 / large 2.

```
pack bs-7, 30 seeds, medium
size    topic       clue%   avg  2-3%  7+% topic%  two filler% splits filled failed mean_s  p90_s
small   none           15  4.25    36   10      0  5.9       8    4.5     30      0   1.45   1.76
small   bih            16  4.13    37    7     25  5.7       4    5.4     30      0   1.51   1.80
small   sport          16  4.18    37    7     29  5.2       6    5.3     30      0   1.49   1.62
small   muzika         16  4.11    37    6     27  5.4       6    5.5     30      0   1.48   1.76
medium  none           15  4.27    34    8      0  7.4       7    6.0     30      0   1.89   2.18
medium  bih            16  4.12    37    5     25  6.9       5    7.6     30      0   2.11   2.41
medium  sport          16  4.13    37    5     29  6.9       5    7.6     30      0   2.04   2.42
medium  muzika         16  4.11    36    5     25  6.1       5    7.5     30      0   2.01   2.33
large   none           18  4.10    36    6      0 12.8       9   11.8     30      0   2.15   2.67
large   bih            20  3.95    39    4     26 12.8       7   15.0     30      0   2.60   3.10
large   sport          19  4.03    38    4     26 10.5       6   14.8     30      0   2.54   3.15
large   muzika         20  3.93    40    3     27 11.7       8   15.5     30      0   2.63   3.12
```

With 4 fills for medium (not shipped): general 14 % / 4.29, bih 17 % / 4.13 / topic 25 %,
2.5–2.7 s. No gain on topic share, so medium stays at 3.

Constants: `START_DENSITY` 0.08, `MAX_RUN` 11, `FILL_BUDGET` 4,000 nodes, `CANDIDATE_CAP` 60,
`MAX_SPLITS` 30, `SPLIT_SLOTS` 4, `SPLIT_LENGTH_BIAS` 0. A sweep over these (workspace
`tune1.txt`) moved 7+ answers by at most a point, so the defaults stayed.

Against the v1 goals:

| goal | result | |
|---|---|---|
| medium clue cells ≤ 17 % | 15–16 % (old 20–21 %) | met |
| medium average answer ≥ 4.2 | 4.27 general, 4.11–4.13 topic (old 3.65–3.78) | met for general, missed by ~0.1 for topic |
| medium 7+ answers ≥ 12 % | 5–8 % (old 6–8 %) | **missed** |
| small clue cells ≤ 15 % | 15 % general, 16 % topic (old 20–21 %) | met for general, missed by 1 point for topic |
| every seed fills, large included | 360 / 360 | met |
| topic share no worse | average of bih/sport/muzika: small 27 % (old 30 %), medium 26 % (old 27 %), large 26 % (old 26 %); per topic −4 to +3 points | **missed** for small (−3 points), within noise for medium and large |
| live ≤ 5 s for nine in ten medium | p90 2.2–2.4 s | met |
| bank ≤ 10 s per medium | mean ~2 s | met |

2–3 letter answers fell from 50–56 % to 34–40 % in every size; two-letter answers per grid
roughly halved.

**7+ letters.** The adaptive fill avoids long slots: they run dry first and get split. More
long words alone (batches 904–907) didn't move it. Next levers, in order: plurals and other
reviewed long batches (part 4), one-letter answers (part 1) so splits cost less, and a
`_score` term for long answers once the word list can support it.

**Special editions.** A fixed multi-word solution must be spelled by grid letters. Without
help the word-level fill rejected rare letters (F, H) at crossings and spelled the HTF 2026
solution in 0/30 large grids. `Options.letters` now makes the filler try words with still
missing letters first, and grids without them are discarded: 30/30, against 12/30 for the
old generator.

**Speed.** The first working version took ~8 s per grid. Keeping per-slot candidate counts
up to date and reading small domains straight from the bitset in rank order gave identical
grids 6× faster.
