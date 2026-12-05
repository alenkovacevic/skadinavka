# Adaptive Word-Level Generator Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the cell-by-cell grid filler with a word-level filler that starts from a sparse clue layout and adds clue cells only where the words run out, so grids have fewer clue cells and longer answers.

**Architecture:** A new module `backend/skandi/wordfill.py` holds the layout rules, the word index (bitsets per length, position and letter), the word-level search and the splitting loop. `generator.fill()` keeps its signature and `Fill` result but calls `wordfill.adaptive_fill()` instead of the old `Filler`, which is deleted. A benchmark tool `backend/tools/grid_stats.py` measures both generators the same way, and the new generator ships with pack bs-7.

**Tech Stack:** Python 3.9+ (no `int.bit_count`), pytest, no new dependencies.

**Spec:** `docs/superpowers/specs/2026-12-03-adaptive-generator-design.md`

## Global Constraints

- Determinism: pack + seed + options give the same grid. All randomness comes from the `random.Random(seed)` that `fill()` creates; budgets count nodes and attempts, never seconds.
- Grid rules exactly as `skandi/validate.py` checks them: every letter is in at least one word of 2+ letters; every inner clue cell starts at least one word; frame cells that start nothing become blank (`extract_placements` already does this); no word twice; every word in the pack; title area untouched; digraphs are one cell.
- `fill(pack, opts, seed, fills=None) -> Fill` keeps its signature and the `Fill`/`Placement` fields. `extract_placements`, `puzzle.py`, `api/`, `tools/special_edition.py` don't change.
- Word weights come from `skandi.pack.word_weights(pack, topic, difficulty)`; words with weight 0 are never placed.
- The 2-letter cap is `generator._max_two(layout, size)`. Fillers are limited only by `FILLER_WEIGHT` and the filler term in `_score`, as today.
- Python 3.9: count bits with `bin(x).count("1")`.
- Imports: `wordfill` imports `Layout`, `FREE_K`, `FIXED_K`, `GenerationError` from `generator` at module level; `generator` imports `wordfill` inside `fill()` (no import cycle at load time).
- Commits: no `Co-Authored-By` or "Generated with Claude" lines. Commit only the files the task names.
- Tests run from `backend/`: `../.venv/bin/python -m pytest -q tests` (85 pass before this plan).
- v1 acceptance (spec "Goals"), 30 seeds per size, medium difficulty: medium inner clue cells ≤ 17 % on average, average answer ≥ 4.2, 7+ letter answers ≥ 12 %; small inner clue cells ≤ 15 %; every seed fills, large included; topic share no worse than the baseline; bank ≤ 10 s per medium puzzle; live ≤ 5 s for nine in ten medium puzzles.

## Review Focus

- **Large grids (12×16)** were never tried in the spike: every seed must fill and the bank must not stall on them. → existing `test_puzzles_follow_grid_rules` covers large; Task 6 measures large.
- **Topic puzzles** lose the old "end the word here if it's on topic" bias: topic share must not drop below the baseline. → Task 1 records the per-topic baseline; Task 6 compares.
- **Special editions** (`pack.boost`, fixed solution "HACK THE FUTURE"): a sparser grid has fewer letters to spell a fixed solution. → Task 5 `test_special_edition_pack_still_builds`.
- **A start layout the words can't fill at all**: the filler must split its way out, never loop forever. → Task 4 `test_adaptive_fill_recovers_from_impossible_layout`.
- **Two-letter cap near its limit**: splits must not produce more 2-letter slots than `max_two`. → Task 4 `test_splits_respect_two_letter_cap`.

---

### Task 1: Benchmark tool `grid_stats.py` and the baseline

**Files:**
- Create: `backend/tools/grid_stats.py`
- Test: `backend/tests/test_grid_stats.py`
- Modify: `docs/superpowers/specs/2026-12-03-adaptive-generator-design.md` (new "Baseline (old generator)" section)

**Interfaces:**
- Produces: `measure(pack: Pack, size: str, seeds: int, topic: Optional[str] = None, difficulty: str = "medium", fills: Optional[int] = None) -> Dict[str, float]` with keys `inner_clue_share`, `avg_len`, `two_three_share`, `seven_plus_share`, `topic_share`, `two_letter`, `filler_share`, `splits`, `filled`, `failed`, `mean_s`, `p90_s`. Shares are 0–1 fractions averaged over filled seeds; `splits` reads `f.stats.get("splits", 0)`.
- Inner clue share of one grid: `"#"` cells among the free cells of `generator.Layout(W, H, TITLE_AREA[size])` (its `order`), divided by `len(order)`.
- CLI: `python backend/tools/grid_stats.py [--pack bs-6] [--sizes small,medium,large] [--topics none,bih,...] [--seeds 30] [--difficulty medium] [--fills N]`, one line per (size, topic), columns in the dict's order, shares printed as whole percentages.

- [ ] **Step 1: Write the failing test** `test_measure_reports_every_number(pack)` (module-scoped fixture `pack = load_pack_version(latest_pack_version("bs"))`, import the tool the way `tests/test_topic_share.py` does): `m = measure(pack, "small", 2)`; assert the 12 keys are present, `m["filled"] + m["failed"] == 2`, `0 < m["inner_clue_share"] < 1`, `m["avg_len"] >= 2`, `0 <= m["seven_plus_share"] <= 1`.
- [ ] **Step 2: Run it.** `../.venv/bin/python -m pytest -q tests/test_grid_stats.py` → FAIL, module not found.
- [ ] **Step 3: Implement `measure` and the CLI** in `backend/tools/grid_stats.py`, with the same path setup as `tools/topic_share.py`. Time each `fill()` with `time.perf_counter()` in the tool only.
- [ ] **Step 4: Run the test.** → PASS.
- [ ] **Step 5: Record the baseline.** `cd backend && ../.venv/bin/python tools/build_pack.py bs --version 999 --strict`, then `../.venv/bin/python tools/grid_stats.py --pack bs-999 --sizes small,medium,large --topics none,bih,sport,muzika --seeds 30`, then `rm packs/bs-999.json`. Paste the output as a table in a new "Baseline (old generator)" section at the end of the spec.
- [ ] **Step 6: Commit** `backend/tools/grid_stats.py`, `backend/tests/test_grid_stats.py`, the spec: `Add grid_stats benchmark and record the old generator's baseline`.

### Task 2: Layout rules, start layout and word index

**Files:**
- Create: `backend/skandi/wordfill.py`
- Test: `backend/tests/test_wordfill.py`

**Interfaces:**
- Consumes: `generator.Layout` (`W`, `H`, `kind`, `order`), `FREE_K`, `GenerationError`; `pack.word_weights`.
- Produces:
  - `Slot = Tuple[int, ...]`: cell indices (`r * W + c`) of a run of 2+ letter cells, left to right or top to bottom.
  - `slots_of(lay: Layout, clue: FrozenSet[int], max_run: int = MAX_RUN) -> Optional[List[Slot]]`: all across slots in grid order, then all down slots. `clue` holds inner (free) cells only; frame cells count as clue cells. Returns `None` if a run is longer than `max_run`, a letter cell is in no slot, or a cell of `clue` starts no slot (neither the cell to its right starts an across slot nor the cell below starts a down slot).
  - `start_layout(lay: Layout, rng: random.Random, density: float = START_DENSITY, max_run: int = MAX_RUN) -> Tuple[FrozenSet[int], List[Slot]]`: places `round(density * len(lay.order))` clue cells, each drawn at random among the 8 free cells whose row plus column already hold the fewest clue cells (candidates shuffled with `rng` before the stable sort); redraws until `slots_of` accepts, at most `START_TRIES` times, then raises `GenerationError`.
  - `class WordIndex`: `by_len: Dict[int, List[int]]` (word ids per length, pack order), `tokens: Dict[int, Tuple[int, ...]]`, `weight: Dict[int, float]`, `full: Dict[int, int]` (bitset of all words of that length), `match: Dict[Tuple[int, int, int], int]` ((length, position, token) → bitset over positions in `by_len[length]`).
  - `word_index(pack: Pack, topic: Optional[str], difficulty: str) -> WordIndex`: only words with weight > 0; cached by `(pack.version, topic, difficulty)` like `trie_for`.
  - Constants: `START_DENSITY = 0.08`, `MAX_RUN = 11`, `START_TRIES = 200`.

- [ ] **Step 1: Write the failing tests** in `test_wordfill.py` (`Layout(5, 5, None)` has free cells in rows and columns 1–4):
  - `test_open_layout_has_one_slot_per_row_and_column`: `slots_of(lay, frozenset())` gives 8 slots of length 4.
  - `test_letter_in_no_word_is_rejected`: clue cells (1,2) and (2,1) leave (1,1) in no word → `None`.
  - `test_clue_cell_must_start_a_word`: clue cell (4,4) → `None`.
  - `test_long_run_rejected`: `slots_of(lay, frozenset(), max_run=3)` → `None`.
  - `test_start_layout_is_valid_and_deterministic`: medium layout (`Layout(*SIZES["medium"], TITLE_AREA["medium"])`); two calls with `random.Random(5)` return equal results; `slots_of` accepts the clue set; it has `round(0.08 * len(lay.order))` cells.
  - `test_word_index_bitsets(pack)`: for every length L in `idx.by_len`, `idx.full[L] == (1 << len(idx.by_len[L])) - 1`, and for the first word of that length, its bit is set in `idx.match[(L, p, tok)]` for each position p.
- [ ] **Step 2: Run them.** `../.venv/bin/python -m pytest -q tests/test_wordfill.py` → FAIL, `skandi.wordfill` not found.
- [ ] **Step 3: Implement** the interfaces above.
- [ ] **Step 4: Run the tests.** → PASS.
- [ ] **Step 5: Commit** both files: `wordfill: layout rules, sparse start layout and word index`.

### Task 3: Word-level search `fill_slots`

**Files:**
- Modify: `backend/skandi/wordfill.py`
- Test: `backend/tests/test_wordfill.py`

**Interfaces:**
- Consumes: `Slot`, `WordIndex`, `slots_of`, `start_layout`.
- Produces:
  - `@dataclass class SlotFill`: `ok: bool`, `words: List[int]` (word id per slot, same order as `slots`; empty unless ok), `wipe: List[int]` (per slot, how often its candidates were cut to none), `nodes: int`.
  - `fill_slots(slots: List[Slot], idx: WordIndex, rng: random.Random, budget: int = FILL_BUDGET, max_two: int = 10**9) -> SlotFill`.
  - Constants: `FILL_BUDGET = 4000` (nodes), `CANDIDATE_CAP = 60` (words tried per slot visit).
- The search, which the tests don't pin down:
  - Crossings are pairs of slots that share a cell.
  - Candidate order is fixed once per call: for each length in sorted order, word ids sorted by `rng.random() ** (1 / weight)` descending.
  - Each node takes the unfilled slot with the fewest candidates (`bin(dom).count("1")`; lowest index on ties) and tries up to `CANDIDATE_CAP` of its candidates in that order, skipping used words and 2-letter words once `max_two` are placed.
  - Placing a word ANDs each unfilled crossing slot's candidates with `idx.match[(len, pos, token)]`; an empty result adds 1 to that slot's `wipe` and rejects the word.
  - Going past `budget` nodes ends the search with `ok=False`; no exception escapes.

- [ ] **Step 1: Write the failing tests.** Helper `tiny_pack(version: str, answers: List[str]) -> Pack` builds `Word(id=i, answer=a, cells=tuple(to_cells(a)), tokens=tuple(TOKEN_ID[c] for c in to_cells(a)), topics=frozenset(), band=1, clues=("x", "y"), filler=False)` for each answer.
  - `test_fills_a_word_square`: `tiny_pack("sq-1", ["KOS", "ALE", "PAS", "KAP", "OLA", "SES"])` on `Layout(4, 4, None)` with no inner clue cells (rows KOS/ALE/PAS, columns KAP/OLA/SES) → `ok`, six distinct words, and the letters agree at every shared cell.
  - `test_reports_wipe_when_impossible`: same layout, `tiny_pack("sq-2", ["KOS", "ALE", "PAS"])` → `ok is False`, `sum(wipe) > 0`.
  - `test_same_rng_same_fill(pack)`: a medium `start_layout` from `random.Random(1)`; two `fill_slots` calls with `random.Random(3)` return equal `ok`, `words` and `wipe`.
  - `test_two_letter_cap_holds`: `tiny_pack("two-1", ["AB", "CD", "AC", "BD"])` on `Layout(3, 3, None)` (two across and two down 2-letter slots), `max_two=1` → `ok is False`.
- [ ] **Step 2: Run them.** → FAIL, `fill_slots` not found.
- [ ] **Step 3: Implement `fill_slots`** as described.
- [ ] **Step 4: Run the tests.** → PASS.
- [ ] **Step 5: Commit** both files: `wordfill: word-level search with wipe counts`.

### Task 4: Splitting and `adaptive_fill`

**Files:**
- Modify: `backend/skandi/wordfill.py`
- Test: `backend/tests/test_wordfill.py`

**Interfaces:**
- Consumes: `slots_of`, `start_layout`, `fill_slots`, `WordIndex`.
- Produces:
  - `split(lay: Layout, clue: FrozenSet[int], slots: List[Slot], wipe: List[int], idx: WordIndex, rng: random.Random, max_two: int) -> Optional[Tuple[FrozenSet[int], List[Slot]]]`: looks at the 4 slots with the highest `wipe` (ties by index). Each cell of those slots is a candidate new clue cell if `slots_of` accepts the result. Score = sum over the new slots it creates of `len(idx.by_len.get(L, []))`; reject the candidate if the layout would then have more 2-letter slots than `max_two`. Return the best (ties broken with `rng`), or `None` if no cell works.
  - `@dataclass class AdaptiveResult`: `clue: FrozenSet[int]`, `slots: List[Slot]`, `words: List[int]`, `splits: int`, `nodes: int`.
  - `adaptive_fill(lay: Layout, idx: WordIndex, rng: random.Random, max_two: int) -> Optional[AdaptiveResult]`: `start_layout`, then loop: two `fill_slots` tries, summing their `wipe`; success → return; else `split` and repeat. Return `None` after `MAX_SPLITS` splits or when `split` returns `None`.
  - `grid_tokens(lay: Layout, clue: FrozenSet[int], slots: List[Slot], words: List[int], idx: WordIndex) -> List[List[str]]`: `ALPHABET[token]` for letters, `"#"` for frame and inner clue cells, `"*"` for the title area — the old `Filler.grid_tokens` format.
  - Constant: `MAX_SPLITS = 30`.

- [ ] **Step 1: Write the failing tests:**
  - `test_split_keeps_layout_rules(pack)`: medium `start_layout`; `wipe` is 5 for the longest slot and 0 elsewhere; the returned clue set has one more cell and `slots_of` accepts it.
  - `test_adaptive_fill_recovers_from_impossible_layout(pack, monkeypatch)`: `short = Pack("short-1", "bs", [], [w for w in pack.words if len(w.tokens) <= 3])`; `monkeypatch.setattr(wordfill, "START_DENSITY", 0.0)`; `adaptive_fill(Layout(5, 5, None), word_index(short, None, "medium"), random.Random(1), max_two=99)` returns a result with `splits >= 1` and every slot of length ≤ 3.
  - `test_splits_respect_two_letter_cap(pack)`: `adaptive_fill` on `Layout(*SIZES["small"], None)` with `max_two=2` → at most 2 slots of length 2.
  - `test_adaptive_grid_follows_rules(pack)`: `adaptive_fill` on the medium layout; `extract_placements(grid_tokens(...), trie_for(pack, None, "medium"))` raises nothing, its word ids are distinct, and every letter cell of the grid lies in some placement.
- [ ] **Step 2: Run them.** → FAIL, `adaptive_fill` not found.
- [ ] **Step 3: Implement** `split`, `adaptive_fill`, `grid_tokens`.
- [ ] **Step 4: Run the tests.** → PASS.
- [ ] **Step 5: Commit** both files: `wordfill: split where the fill runs dry`.

### Task 5: `generator.fill()` uses the adaptive filler; old filler removed

**Files:**
- Modify: `backend/skandi/generator.py`: module docstring; delete `_viable`, `Filler`, `_Abort`, `TARGET_CLUE_DENSITY`, `TWO_LETTER_CLUE_FACTOR`, `NODE_BUDGET`; rewrite the loop in `fill()`; extend `_score`
- Modify: `README.md`, "The grid engine" list (lines 55–60)
- Test: `backend/tests/test_engine.py`

**Interfaces:**
- Consumes: `word_index`, `adaptive_fill`, `grid_tokens`.
- Produces:
  - `fill()` keeps its signature. `Fill.stats` gains `"splits": int` and `"innerClueShare": float` (rounded to 3 places).
  - `_score(share: float, two_share: float, filler_share: float, opts: Options, clue_share: float, avg_len: float) -> float` = today's score `- 2.0 * clue_share + 0.3 * (avg_len - 4.0)`.
  - Loop: `for attempt in range(1, plan["attempts"] + 1)`: `res = adaptive_fill(layout, idx, rng, max_two)`; skip `None`; else `extract_placements(grid_tokens(...), trie)` and score as today. The early `break` (topic and 2-letter targets met) applies only once `compared >= 2`.
  - `SEARCH` attempts become `{"small": 20, "medium": 20, "large": 30}` (each attempt is a whole adaptive run); `fills` stay as they are.

- [ ] **Step 1: Write the failing tests** in `test_engine.py`:
  - `test_fill_reports_splits_and_density(pack)`: `f = fill(pack, Options(size="medium"), 4)`; `"splits" in f.stats` and `0 < f.stats["innerClueShare"] < 0.25`.
  - `test_special_edition_pack_still_builds(pack)`: `special = Pack(pack.version + "-se", pack.language, pack.topics, pack.words, boost={w.id: 3.0 for w in pack.words if "F" in w.cells or "H" in w.cells})`; for seeds 1–5, `build_puzzle(special, Options(size="medium"), seed, solution_text="HACK THE FUTURE")` either raises `GenerationError` or passes `check_puzzle`; at least one seed passes.
- [ ] **Step 2: Run them.** → FAIL, `KeyError: 'splits'`.
- [ ] **Step 3: Rewrite `fill()`**, delete the old filler, and update the module docstring and the README list: sparse start layout → word-level fill, hardest slot first → a clue cell added where a slot runs dry → several fills compared.
- [ ] **Step 4: Run the whole suite.** `../.venv/bin/python -m pytest -q tests` → all pass. If an existing test fails, fix the filler, not the test.
- [ ] **Step 5: Commit** `generator.py`, `test_engine.py`, `README.md`: `Generator: adaptive word-level fill replaces the cell-by-cell filler`.

### Task 6: Pack bs-7, tuning to the v1 goals, acceptance record

**Files:**
- Create: `backend/packs/bs-7.json` (built by the tool)
- Modify: constants in `backend/skandi/wordfill.py` and `generator.py`, only if tuning needs it
- Modify: the spec (new "Acceptance (v1)" section), `README.md` (pack name, word count, generation times)

- [ ] **Step 1: Build the pack.** `cd backend && ../.venv/bin/python tools/build_pack.py bs --version 7 --strict` → 0 errors, about 7,355 words.
- [ ] **Step 2: Run the suite** (bs-7 is now the latest pack). → all pass.
- [ ] **Step 3: Measure.** `../.venv/bin/python tools/grid_stats.py --pack bs-7 --sizes small,medium,large --topics none,bih,sport,muzika --seeds 30`, and medium once more with `--fills 4` (the bank setting).
- [ ] **Step 4: Compare with the v1 goals and the Task 1 baseline.** If a goal is missed, tune only `START_DENSITY`, `MAX_RUN`, `MAX_SPLITS`, `FILL_BUDGET`, `CANDIDATE_CAP`, the two new `_score` weights and `SEARCH`, then repeat Step 3 and the suite. Stop when the goals are met or the constants stop helping; then write down which goal is missed and by how much.
- [ ] **Step 5: Record** the final table and constants in an "Acceptance (v1)" section of the spec; update the README numbers.
- [ ] **Step 6: Commit** `backend/packs/bs-7.json`, the tuned source files, the spec, `README.md`: `Pack bs-7 and v1 tuning of the adaptive generator`. Deploying and refilling the bank (`python -m api.bank`) wait for the user.
