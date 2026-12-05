# Longer answers, fewer clue cells — design

Date: 2026-12-02 · Status: agreed in conversation; part 4 started, parts 1–2 wait for approval of this doc; part 3 is replaced by [2026-12-03-adaptive-generator-design.md](2026-12-03-adaptive-generator-design.md)

## Why

Our grids feel busy next to a typical newspaper križaljka: too many clue cells and too many
2–3 letter answers. Measured on 7 reference puzzles and 8 of our fills per size
(pack bs-6):

| | reference 11×11 | ours small 9×10 | ours medium 10×13 |
|---|---|---|---|
| clue cells inside the frame | 10 % | 20 % | ~25 % |
| average answer length | 5.0 | 3.7 | 3.7 |
| 2–3 letter answers | ~25 % (+ ~10 % one-letter) | 52 % | 55 % |
| 7+ letter answers | ~30 % | 6 % | 7 % |

The reference gets there with: about one inner clue cell per row and per column; clued one-letter
answers (O "simbol nule", S "sekunda", E "energija", I "Italija"); 1–2 empty grey cells;
and a big vocabulary of long words. Ours is limited by the generator's clue density
(`TARGET_CLUE_DENSITY = 0.25`) and by the pack: 6,391 words, only 496 of 9 letters and 318
of 10. On 2026-11-30 lowering the density alone (0.25 → 0.20) changed nothing, because the
pack can't fill longer runs.

## Goals

Medium grid targets (small and large scale the same way):

- inner clue cells ≈ 15 % (now ~25 %)
- average answer length ≥ 4.5 (now 3.7)
- 2–3 letter answers ≤ 35 % (now 55 %)
- 7+ letter answers ≥ 15 % (now 7 %)
- live generation no slower than today; bank generation may be slower

## Non-goals

- Copying the reference's fixed 11×11 template or one-per-row layout.
- Reviewing the whole 41.8k lexicon.
- Arrows or any other change to how clues are shown.

## Anti-goals (a failure even if the numbers improve)

- Non-Bosnian words or clues (Croatian/Serbian forms, wrong base forms).
- Grids that look lazy: many grey cells, many one-letter answers.
- The same short answers showing up in puzzle after puzzle.
- Losing determinism: a seed and a pack version must still give the same grid.

## Constraints

- Bosnian only; sensitive words stay out (`data/bs/exclude.txt`).
- Clue rules from `build_pack.py`: ≤ 40 characters; must not contain the answer or a word
  from the same root.
- Digraphs (LJ, NJ, DŽ) are one cell.
- Topic-bound clues stay in their own topic (the `fileri.txt` topic field).
- Every change ships as a new pack version (`build_pack.py bs --version N --strict`).

## Approaches considered

1. **Tune the current generator, grow the pack, add one-letter answers and grey cells**
   (chosen). Builds on the cell-by-cell filler in `skandi/generator.py`. Each part can be
   measured on its own.
2. **Reference-style layout first:** pick the clue-cell pattern first, then fill whole words.
   Gives the most control over the look, but it's a new generator. Kept as the fallback if
   approach 1 misses the targets in part 3.
3. **Only grow the vocabulary.** Not enough: the 30 November measurement showed the
   generator's structure, not just the word supply, forces short answers.

## The four parts, in order

Part 4 runs first because review is the slowest part and nothing else needs to wait for
it. Parts 1 and 2 are built while it runs. Part 3 comes last, tuned against the goals.

### Part 4 — review long words first (started)

- **Candidates:** lexicon words of 7–11 cells that are not in the newest pack, not in
  `exclude.txt` and ranked < 20,000 by frequency. That's 9,830 words, listed in
  `data/bs/long_candidates.tsv` (answer, pos, cells, freq_rank, band, topics), most
  frequent first.
- **Order:** rank < 10,000 first (4,721 words, bands 1–2, used at every difficulty).
  Ranks 10,000–20,000 are band 3: weight 0.03 in easy and 0.3 in medium puzzles, so they
  mostly help hard puzzles and come second.
- **Who reviews:** Claude directly, no Qwen pass. The user decided this because it's
  faster: Qwen got 15–25 % of meanings wrong, so every word needed Claude's check anyway.
- **Per word:** keep or drop.
  - Drop Croatian or Serbian forms, wrong base forms from the source lexicons, inflected
    forms, sensitive words, and words too obscure to clue fairly.
  - Kept words get 2–3 clues (easy, medium, hard), checked with the pack rules and the
    Bosnian spell checker, the same check `review_batch.py` uses.
  - Band comes from the rank (≤ 3,000 → 1, ≤ 10,000 → 2, else 3). Topics are added where
    obvious, using the slugs in `topics.json`.
- **Files:**
  - Kept words go in hand-written batches `data/bs/reviewed/batch_904.tsv`, `batch_905.tsv`,
    … of about 250 words, in the existing format: answer, easy, medium, hard, band, topics.
  - Dropped words go in `exclude.txt` under a comment naming the batch.
- **Checkpoints:** about every 1,000 words, build a new pack version with `--strict`, run
  the tests, and rerun the grid stats (part 3's benchmark) to see how the numbers move.
- **Stop:** when part 3 meets its targets, or when the rank < 20,000 list is done.

### Part 1 — one-letter answers

- **Entries:** hand-written one-cell answers, each with several clues. These are flagged as
  fillers so they get a low weight and a cap.
  - General clues (no topic binding):
    - Roman numerals I V X L C D M ("Rimski broj pet")
    - vitamins A B C D E K
    - compass points S J I Z ("Oznaka za sjever")
    - first and last letter of the alphabet (A, Ž)
    - blood groups A B O
    - clothing sizes S M L
  - Topic-bound clues:
    - units — A amper, V volt, W vat, N njutn, J džul, K kelvin — to `nauka`
    - one-letter chemical symbols H B C N O F P S K V Y I W U — to `nauka`
    - car country codes A B D E F H I L M N P S V — to `geografija`
    - notes C D E F G A H — to `muzika`
  - About 60–80 entries in total. They go in `fileri.txt`, or in a new `jednoslovne.txt`
    if the builder can make the pack builder treat it like `fileri.txt`.
- **Rules:** at most 3 per puzzle on small grids and 4 on medium and large. No letter twice
  in one puzzle. Repetition across puzzles is handled by having several clues per letter
  plus the existing swap of clues the player has already seen (`web/src/seenClues.ts`).
- **What changes:**
  - `build_pack.py` accepts 1-cell answers (it rejects them today with `2 <= len(cells)`).
  - Generator: a one-letter run next to a clue cell may end as a clued answer, as long as
    that letter exists in the pack, isn't used yet and the cap isn't reached.
  - `extract_placements` and `validate.py` read 1-cell answers.
  - The player shows "1 slovo".

### Part 2 — grey cells inside the grid

- **What:** a cell inside the grid may be blank: no letter and no clue, drawn like today's
  blank frame cells.
- **When:** the generator uses one only where a clue cell would otherwise start no word.
- **Cap:** 1 on small grids, 2 on medium and large. Each grey cell also adds a penalty in
  `_score`, so fills with fewer of them win.
- **What changes:** generator, `extract_placements`, `validate.py` (the "clue cell starts
  no word" rule becomes "grey cell"), and the grid and print rendering if it doesn't
  already handle blank cells inside the grid.

### Part 3 — lower clue density

- **Benchmark tool** (`backend/tools/grid_stats.py`): N seeds per size, reporting inner
  clue cells %, average answer length, length distribution, one-letter, grey-cell and
  filler counts, fill success rate and time. It's the same measurement as the table at the
  top. It's built first and used at every part-4 checkpoint.
- **Tuning:** lower `TARGET_CLUE_DENSITY` step by step (0.25 → 0.20 → 0.15). Raise the clue
  probability for longer words in `_clue_probability`, and loosen
  `SEARCH_TWO_LETTER_BOUND` once the 2-letter share drops on its own.
- **Fallback:** if the medium targets aren't reached with the pack after part 4, write a
  new design for approach 2 (layout first) before building it.

## Left to the builder

- Exact clue wording for the one-letter entries, as long as it stays within the rules
  above.
- Whether a one-letter answer is clued only when it's needed (the clue cell would
  otherwise start no word) or whenever it's allowed. Start with "only when needed" and
  compare both with the benchmark.
- Step sizes and exact penalty weights in part 3.

## Checkpoint 1 (2026-12-03, after batches 904–907: +964 long words)

8 fills per size, medium difficulty, measured with a scratch script against bs-6 and a
strict dry-run pack (7,355 words):

| | bs-6 small | new small | bs-6 medium | new medium |
|---|---|---|---|---|
| inner clue cells | 20 % | 20 % | 24 % | 23 % |
| average answer length | 3.69 | 3.69 | 3.69 | 3.79 |
| 2–3 letter answers | 52 % | 56 % | 55 % | 51 % |
| 7+ letter answers | 6 % | 8 % | 7 % | 10 % |

Lowering `TARGET_CLUE_DENSITY` to 0.18 or 0.12 (patched at runtime, no code change) left
inner clue cells at 19–24 % with either pack. The target is not what sets the density: the
cell-by-cell fill places clue cells wherever it can't continue a word both ways. More long
words help a little (7+ answers 7 % → 10 %), but part 4 alone won't reach the goals, and
part 3 as written (lower the target) won't either. Approach 2 (layout first) or a change
to how the filler decides where clue cells go is likely needed.
