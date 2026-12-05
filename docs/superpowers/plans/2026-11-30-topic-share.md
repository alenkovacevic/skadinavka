# Topic Share Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Raise the share of on-topic answers in topic puzzles from 9–15% today to the spec's 30%. Do it with topic-bound short answers (initials and names of people from the topic, topic-tagged fillers, short topic words) and keep each of them out of other topics' puzzles.

**Architecture:**
- **Part A (Tasks 1–4)** changes the engine and bank.
  - A clue can be bound to a topic. A word whose clues are all bound to other topics is never used in that topic's puzzle, and a puzzle shows the clue of its own topic.
  - Fillers get topic tags.
  - The bank compares more grids than live generation does.
  - Small grids get a tighter 2-letter limit.
- **Part B (Tasks 5–7)** adds words.
  - Per-topic lists of people (initials, first and last names), each checked against Wikipedia.
  - A ranked pool of short topic words from the unreviewed lexicon, run through the existing Qwen-clue and review pipeline.
- A benchmark tool (Task 1) measures every step.

**Tech Stack:** Python 3.9 (`.venv`), pytest, existing tools in `backend/tools/`, local Qwen via colibri (127.0.0.1:8001), Wikipedia REST API (page summaries).

**Spec:** `spec/Skandinavka generator — product spec.md` (line 12: ≥30% of answers on topic; line 100: 2-letter answers capped, e.g. 15%). The measurements behind this plan are below.

## Measurements this plan is based on (bs-3, 2026-11-30)

- 31–35% of answers in a medium grid are 2 letters, and ~25% are 3 letters. Answers of 5+ letters are already 25–60% on-topic, but the grid has few of them.
- **On-topic 2-letter answers are the biggest lever.** Making existing 2-letter answers count as on-topic (simulating initials) gave:
  - 40 per topic: BiH 23–26%, Muzika 21–24%.
  - 80 per topic: BiH 32–38%, Muzika 33–38%.
  - Every pair (upper bound): 40–48%.
  - No slowdown: 0.4–2.4 s per puzzle.
- Raising the topic weight (×40 → ×200), the clue density or the 2-letter clue factor changes nothing.
- Topic-tagged fillers with off-topic ones **excluded**: nauka 15% → 27–33%, muzika 9% → 13–16%, and 2-letter answers in medium grids 12 → 8–10. Medium BiH and Muzika get slower (2 s → 8–12 s). A ×0.05 weight penalty instead of exclusion still left ~6 off-topic fillers per puzzle.
- 2-letter search bound: small grids at 0.30 are cheap (0.3 s → 0.9 s). Medium at 0.20 takes ~20 s with failures, and medium at 0.15 fails completely.
- Comparing 8 grids instead of 2: +4–9 points, plateaus after 8, ~4× slower.
- Qwen's topic tagging of the 20,000 most frequent lexicon words is used up. 21,441 lexicon words were never tagged: 2,125 of them with 3–5 cells, and the 1,198 proper nouns are mostly politicians and first names.

## Global Constraints

- Only Bosnian words: Bosnian forms (kahva, historija, sedmica). No Croatian-only forms (kruh, žlica, travanj), no Serbian-only or ekavian forms (reka, istorija), and nothing from `data/bs/exclude.txt`.
- People, as initials or names:
  - Only people a Bosnian solver would know, in Bosnian spelling (Kristofor Kolumbo).
  - Historical public figures, and living people in their public role (musicians, athletes, scientists) are allowed.
  - Not allowed: active politicians, political or military leaders of the 1992–95 war, people convicted of war crimes.
  - BiH lists draw on all of the country's communities.
- Clue rules from `build_pack.py`: at most 40 characters, the answer or a word with the same root never appears in its clue, Bosnian Latin letters only, and the Bosnian spell checker passes every clue word.
- The same pack, seed, options and `fills` always give the same puzzle.
- Live generation (when the bank is empty) keeps 2 compared fills.
- Python 3.9: no `match`, no `X | Y` type unions at runtime.
- Commit messages are imperative and capitalised like `Add link previews: …`, with no Co-Authored-By and no "Generated with" lines.
- Tests: `make test` (`cd backend && ../.venv/bin/python -m pytest -q tests` and the web type-check).

## Review Focus

1. **The same answer bound to two topics** (`MS` = a BiH writer and a musician; `KG` = Kragujevac plate and kilogram): it is usable in both topics, shows the clue of the puzzle's topic, and never appears in a third topic. → Task 2 tests `test_clue_follows_puzzle_topic`, `test_restricted_word_kept_out_of_other_topics`.
2. **General puzzles (no topic)** keep every word, including people and tagged fillers, with any clue. → Task 2 test `test_general_puzzle_keeps_all_words`.
3. **Live fallback latency after exclusion**: medium BiH and Muzika go from ~2 s to 8–12 s. → Task 3 gate: if the live medium time is above 6 s, the bank's per-key default goes from 5 to 8.
4. **Wrong or invented facts about people**: every person line carries a Wikipedia title, and the initials must match the name. → Task 5 test `test_initials_match_name` and a summary check of every line.
5. **A share link for a puzzle made with different `fills`**: `puzzle_code` does not include `fills`, so links must read the stored puzzle, not regenerate it. → Task 3 test `test_bank_puzzle_reloads_from_code`.

---

### Task 1: Topic share benchmark tool

**Files:**
- Create: `backend/tools/topic_share.py`
- Create: `docs/topic-share.md` (results log)
- Test: `backend/tests/test_topic_share.py`

**Interfaces:**
- Produces: `measure(pack: Pack, topic: Optional[str], size: str, seeds: int, fills: Optional[int] = None) -> Dict[str, float]` with keys `share` (median on-topic share), `share_min`, `two_letter` (median count of 2-letter answers), `offtopic` (median count of answers not usable in `topic`, per `usable()` from Task 2; always 0 before Task 2), `seconds` (mean per puzzle), `failed` (count of `GenerationError`).
- CLI: `python backend/tools/topic_share.py [--pack bs-3] [--sizes small,medium] [--topics bih,muzika,...] [--seeds 8] [--fills N]` prints one row per topic × size.

- [ ] **Step 1: Write the failing test** (module-scoped `pack` fixture as in `test_engine.py`)

```python
def test_measure_reports_share_and_two_letter(pack):
    m = measure(pack, "nauka", "small", seeds=2)
    assert set(m) == {"share", "share_min", "two_letter", "offtopic", "seconds", "failed"}
    assert 0.0 <= m["share_min"] <= m["share"] <= 1.0
    assert m["failed"] == 0
```

- [ ] **Step 2: Run `cd backend && ../.venv/bin/python -m pytest tests/test_topic_share.py -v`.** Expected: FAIL (import error).
- [ ] **Step 3: Implement `measure` and the CLI.** Seeds are `range(seeds)`. Pass `fills` to `fill` only when it is not None, because the parameter arrives in Task 3.
- [ ] **Step 4: Run the test again.** Expected: PASS.
- [ ] **Step 5: Record the baseline.** Run `.venv/bin/python backend/tools/topic_share.py --pack bs-3 --sizes small,medium --seeds 8` and paste the table into `docs/topic-share.md` under "bs-3 baseline".
- [ ] **Step 6: Commit** `Add topic share benchmark tool`.

### Task 2: Topic-bound clues; tagged fillers

**Files:**
- Modify: `backend/skandi/pack.py` (`Word`, `load_pack`, `word_weights`)
- Modify: `backend/skandi/puzzle.py:39-44,92` (`_pick_clue` and its call)
- Modify: `backend/tools/build_pack.py` (list-line parsing ~104–140, JSON output)
- Modify: `data/bs/fileri.txt`
- Test: `backend/tests/test_engine.py`

**Interfaces:**
- `Word.clue_topics: Tuple[Optional[str], ...]`, parallel to `Word.clues`. A slug means the clue is bound to that topic, and `None` means it can be used anywhere. The pack JSON writes `"clue_topics"` only when some entry is not null, and the loader defaults to all `None`.
- `usable(word: Word, topic: Optional[str]) -> bool` in `pack.py`: returns True if `topic is None`, or if some clue's topic is `None` or equals `topic`.
- `word_weights(...)`: weight `0.0` for words that are not `usable(w, topic)` (the `Trie` skips weight ≤ 0).
- `_pick_clue(word, difficulty, rng, topic=None) -> Tuple[int, str]`: when the word has any bound clue, pick from the clues bound to `topic` if there are any, else from the `None` clues, else (general puzzle) from all clues. Otherwise the current difficulty logic applies unchanged. The returned index still points into `word.clues`.
- A bound clue also adds its topic to `Word.topics`, so it counts as on-topic.
- `fileri.txt` line format: `ANSWER;clue;band;topic`. The optional 4th field is one slug and binds that clue. The same answer may appear on several lines with different topics.
- `data/bs/ljudi/<slug>.txt` (filled in Task 5): every clue in it is bound to `<slug>`, and its words are not fillers.

- [ ] **Step 1: Write the failing tests**

```python
def _w(pack, answer):
    return next(w for w in pack.words if w.answer == answer)

def test_tagged_filler_is_bound(pack):
    fe = _w(pack, "FE")
    assert fe.filler and fe.topics == frozenset({"nauka"}) and fe.clue_topics == ("nauka",)

def test_restricted_word_kept_out_of_other_topics(pack):
    assert word_weights(pack, "muzika", "medium")[_w(pack, "FE").id] == 0.0
    assert word_weights(pack, "nauka", "medium")[_w(pack, "FE").id] > 0
    assert word_weights(pack, "muzika", "medium")[_w(pack, "DO").id] > 0

def test_clue_follows_puzzle_topic(pack):
    kg = _w(pack, "KG")
    assert usable(kg, "nauka") and usable(kg, "geografija") and not usable(kg, "bih")
    rng = random.Random(0)
    assert all(_pick_clue(kg, "medium", rng, "nauka")[1] == "Kilogram, skraćeno" for _ in range(10))

def test_general_puzzle_keeps_all_words(pack):
    wt = word_weights(pack, None, "medium")
    assert all(wt[w.id] > 0 for w in pack.words)
```

- [ ] **Step 2: Run them.** Expected: FAIL (`clue_topics` / `usable` missing).
- [ ] **Step 3: Implement** the `Word` field, the loader, `usable`, `word_weights`, `_pick_clue` (with `opts.topic` passed at `puzzle.py:92`), and the parsing in `build_pack.py`. Under `--strict`, an unknown slug in the 4th field, or a 4th field in any file other than `fileri.txt`, is an error.
- [ ] **Step 4: Tag `fileri.txt` by clue.** `Simbol za …` → `nauka`; `…, skraćeno` (units) → `nauka`; `… ton solmizacije` → `muzika`; `Internetska domena …` and `Registarska oznaka …` → `geografija`. Pronouns, conjunctions, prepositions and interjections stay unbound. Run `make pack`, which writes the next pack version.
- [ ] **Step 5: Run `make test`.** Expected: all pass, including `test_puzzles_follow_grid_rules` for every size and topic.
- [ ] **Step 6: Measure.** Run `topic_share.py` on the new pack (`--sizes small,medium --seeds 8`). Expected: `offtopic` = 0 everywhere and nauka's median ≥ 25%. Add the table to `docs/topic-share.md`.
- [ ] **Step 7: Commit** `Bind clues to topics; keep topic fillers out of other topics`.

### Task 3: Bank compares more grids than live generation

**Files:**
- Modify: `backend/skandi/generator.py:644-698` (`fill`)
- Modify: `backend/skandi/puzzle.py:81` (`build_puzzle`)
- Modify: `backend/api/bank.py` (`refill`, `refill_parallel`, `_build`)
- Test: `backend/tests/test_engine.py`, `backend/tests/test_bank.py`

**Interfaces:**
- `fill(pack, opts, seed, fills: Optional[int] = None) -> Fill`: a set `fills` replaces `SEARCH[size]["fills"]`, and attempts become `max(SEARCH[size]["attempts"], 25 * fills)`.
- `build_puzzle(pack, opts, seed, fills: Optional[int] = None) -> Dict`
- `bank.BANK_FILLS = int(os.environ.get("SKANDI_BANK_FILLS", "4"))`. `refill(store, pack, per_key, budget, options=None, fills=BANK_FILLS)` and `refill_parallel(store, pack, per_key, workers, fills=BANK_FILLS)` pass it on. The live path in `api/main.py` is unchanged.

- [ ] **Step 1: Write the failing tests**

```python
def test_fills_is_deterministic(pack):
    o = Options(size="small", topic="bih")
    assert build_puzzle(pack, o, 7, fills=4)["grid"] == build_puzzle(pack, o, 7, fills=4)["grid"]

def test_fills_caps_compared_grids(pack):
    f = fill(pack, Options(size="small", topic="muzika"), 3, fills=4)
    assert 1 <= f.stats["fillsCompared"] <= 4
```

In `test_bank.py`, add `test_bank_puzzle_reloads_from_code`: run `refill` for one option with `fills=4`, take the puzzle with `take_ready`, and assert that `store.get_puzzle(code)` equals the saved puzzle.

- [ ] **Step 2: Run them.** Expected: FAIL (unexpected keyword `fills`).
- [ ] **Step 3: Pass `fills` through `fill` → `build_puzzle` → bank.**
- [ ] **Step 4: Run `make test`.** Expected: PASS.
- [ ] **Step 5: Measure.** Run `topic_share.py --sizes small,medium --seeds 8 --fills 4`, and again without `--fills` (live). Gate: if the live medium `seconds` is above 6 for any topic, change the bank's per-key default from 5 to 8, both `SKANDI_BANK_PER_KEY` in `api/main.py` and `PER_KEY` in the Makefile `bank` target. Add both tables to `docs/topic-share.md`.
- [ ] **Step 6: Commit** `Compare more grids for banked puzzles than for live ones`.

### Task 4: Tighter 2-letter limit for small grids

**Files:**
- Modify: `backend/skandi/generator.py:634,654`
- Test: `backend/tests/test_engine.py`

**Interfaces:**
- `SEARCH_TWO_LETTER_BOUND: Dict[str, float] = {"small": 0.30, "medium": 0.45, "large": 0.45}`. Medium stays at 0.45, because stricter bounds were too slow or failed.
- `max_two_letters(size: str) -> int` returns the cap `fill` computes inline today: `max(3, int(expected_words * SEARCH_TWO_LETTER_BOUND[size]))`.

- [ ] **Step 1: Write the failing test**

```python
@pytest.mark.parametrize("topic", [None, "bih", "muzika"])
def test_small_grid_two_letter_cap(pack, topic):
    f = fill(pack, Options(size="small", topic=topic), 11)
    assert sum(p.length == 2 for p in f.placements) <= max_two_letters("small")
    assert max_two_letters("small") < max_two_letters("medium")
```

- [ ] **Step 2: Run it.** Expected: FAIL (import error).
- [ ] **Step 3: Implement the per-size bound and `max_two_letters`.**
- [ ] **Step 4: Run `make test`, then `topic_share.py --sizes small --seeds 8 --fills 4`.** Gate: small `seconds` ≤ 2 and `failed` = 0. Otherwise set small back to 0.45 and record why in `docs/topic-share.md`.
- [ ] **Step 5: Commit** `Cap 2-letter answers at 30% in small grids`.

### Task 5: People per topic: initials and names

**Files:**
- Create: `data/bs/ljudi/{bih,muzika,sport,nauka,geografija}.txt`, plus `priroda`, `zivotinje` and `hrana` where there are enough well-known people
- Create: `backend/tools/verify_people.py`
- Modify: `backend/tools/build_pack.py` (read `data/bs/ljudi/*.txt`)
- Test: `backend/tests/test_people.py`

**Interfaces:**
- Line format: `ANSWER;clue;band;Wikipedia title`. Examples:
  - `MS;Inicijali pisca Selimovića;1;Meša Selimović`
  - `MEŠA;Ime pisca Selimovića;1;Meša Selimović`
  - `TESLA;Prezime izumitelja Nikole;1;Nikola Tesla`

  The Wikipedia title is required, and every clue is bound to the file's topic (Task 2).
- `initials(name: str) -> List[str]` in `verify_people.py`: the first cell (via `to_cells`, so `Ljubomir` → `LJ`) of the first and the last word of the name.
- Build checks for `ljudi/` lines (errors under `--strict`): a 2-cell answer must equal `initials(title)` and its clue must start with `Inicijali`. A longer answer must equal the cells of one word of the title.
- CLI: `python backend/tools/verify_people.py [--topic bih]` fetches each title's summary from `https://{bs,hr,sr,en}.wikipedia.org/api/rest_v1/page/summary/<title>` (first language found; generic User-Agent `skandinavka-verify/1.0`; 1 request per second; cached in `data/bs/ljudi/.cache.json`, which is gitignored). It writes `data/bs/ljudi/verify.tsv` (answer, clue, title, lang, found, extract up to 300 characters).

- [ ] **Step 1: Write the failing tests**

```python
def test_initials_match_name():
    assert initials("Meša Selimović") == ["M", "S"]
    assert initials("Ljubomir Simović") == ["LJ", "S"]
    assert initials("Kemal Monteno") == ["K", "M"]

def test_every_person_line_is_consistent(pack):
    for w in pack.words:
        for clue, topic in zip(w.clues, w.clue_topics):
            if clue.startswith("Inicijali"):
                assert len(w.cells) == 2 and topic is not None
```

- [ ] **Step 2: Run them.** Expected: FAIL (import error).
- [ ] **Step 3: Implement `initials`, the fetch tool and the `ljudi/` checks in `build_pack.py`.**
- [ ] **Step 4: Write the lists**, following the Global Constraints on people:
  - **bih:** writers, poets, scientists, artists, actors, historical figures, and others who gave something to BiH. At least 120 people.
  - **muzika:** Bosnian and ex-YU musicians, singers and composers, plus world-famous composers. At least 100 people.
  - **sport:** athletes, coaches and clubs' legends. At least 100 people.
  - **nauka:** scientists and inventors. At least 80 people.
  - **geografija:** explorers and travellers. At least 30 people.

  Each person gets an initials line, plus first-name and last-name lines when those have 3–7 cells. Goal: at least 70 different initials per list for bih, muzika and sport, because 80 gave 32–38% in the simulation.
- [ ] **Step 5: Verify the facts.** Run `verify_people.py` for every topic. Remove every line whose title was not found, and every line whose clue the summary does not support. Then run `make pack` and `make test`. Expected: PASS.
- [ ] **Step 6: Measure.** Run `topic_share.py --sizes small,medium --seeds 8 --fills 4`. Gate: medium medians for bih and muzika ≥ 25%. If a topic is lower, add initials with new letter pairs. Record the result in `docs/topic-share.md`.
- [ ] **Step 7: Commit** `Add people per topic: initials and names`.

### Task 6: Candidate pool of short topic words

**Files:**
- Create: `backend/tools/topic_candidates.py`
- Create: `data/bs/candidates/<slug>.txt`, one per topic (line format `ANSWER;note`, `#` comments)
- Test: `backend/tests/test_topic_candidates.py`

**Interfaces:**
- `Candidate` dataclass: `answer: str, cells: int, topics: Tuple[str, ...]` (sorted), `source: str` (`"qwen"`, `"list"` or `"qwen+list"`), `pos: str, freq_rank: int`. A list word with no lexicon row gets `pos="noun"` and `freq_rank=999999`.
- `collect(pack_answers: Set[str], excluded: Set[str], lexicon: Dict[str, Dict], qwen_topics: Dict[str, List[str]], lists: Dict[str, List[str]], max_cells: int = 7) -> List[Candidate]`, sorted by topics, then cells ascending, then freq_rank.
- CLI: `python backend/tools/topic_candidates.py [--max-cells 7] [--per-topic 150]` writes `data/bs/topic_candidates.tsv` (every candidate) and `data/bs/selected_candidates.tsv` in `select_words.py` format (`answer, pos, cells, freq_rank, topics`; the first `--per-topic` per topic, shortest first). It prints a topic × cells table (2, 3, 4, 5, 6–7).
- Candidate rules:
  - Source `qwen`: lexicon words with a topic in `lexicon_topics.tsv` and `pos` other than `propn`.
  - Source `list`: every line of `data/bs/candidates/<slug>.txt`.
  - Drop answers in the newest pack, in `exclude.txt`, or longer than `max_cells`. Merge an answer from several sources into one candidate with all its topics.

- [ ] **Step 1: Write the failing tests** (`LEX`: a small dict fixture with rows for `ROK`, `MESTA` and `SOL`)

```python
def test_skips_pack_and_excluded_words():
    c = collect({"UNA"}, {"MESTA"}, LEX, {"MESTA": ["geografija"], "ROK": ["muzika"]}, {"bih": ["UNA", "BUŽIM"]})
    assert sorted(x.answer for x in c) == ["BUŽIM", "ROK"]

def test_merges_topics_across_sources():
    c = collect(set(), set(), LEX, {"SOL": ["hrana"]}, {"muzika": ["SOL"]})
    assert len(c) == 1 and c[0].topics == ("hrana", "muzika") and c[0].source == "qwen+list"

def test_respects_max_cells():
    c = collect(set(), set(), LEX, {}, {"bih": ["BUŽIM", "HERCEGOVINA"]}, max_cells=7)
    assert [x.answer for x in c] == ["BUŽIM"]
```

- [ ] **Step 2: Run them.** Expected: FAIL (import error).
- [ ] **Step 3: Implement `collect` and the CLI.**
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Tag the rest of the lexicon.** With colibri running, run `.venv/bin/python backend/tools/local_topics.py --pool 41807 --parallel 4`. It resumes and appends to `lexicon_topics.tsv`.
- [ ] **Step 6: Write `data/bs/candidates/<slug>.txt`** for all 8 topics: at least 100 entries of 2–6 cells per topic, mostly 3–5 cells.
  - **bih:** towns, rivers, mountains, lakes, dishes, cultural terms (sofra, hamam, ćilim…).
  - **geografija:** countries, capitals, seas.
  - **sport:** sports, terms (gol, set, as, nokaut…), equipment.
  - **muzika:** genres, instruments, terms (bas, rok, pop, džez, oboa…).
  - **zivotinje, hrana, priroda, nauka:** short terms.
- [ ] **Step 7: Run `topic_candidates.py`** and paste the table into `docs/topic-share.md`. Gate: every topic has ≥ 100 new candidates with ≤ 5 cells. If not, extend that topic's list.
- [ ] **Step 8: Commit** `Add topic candidate pool for short topic words`.

### Task 7: Clue, review and ship the new words

Runs the existing pipeline; no new code.

**Files:**
- Modify: `data/bs/local_clues.tsv`, `data/bs/reviewed/batch_0NN.*` (new batches), `data/bs/exclude.txt` (drops), `docs/topic-share.md`, `README.md` (pack numbers)
- Create: the next `backend/packs/bs-N.json`

- [ ] **Step 1: Write clues.** Run `.venv/bin/python backend/tools/local_clues.py --words data/bs/selected_candidates.tsv --parallel 4`.
- [ ] **Step 2: Review in batches of 300.** Use `review_batch.py export --words data/bs/selected_candidates.tsv`, write the edits, then `review_batch.py apply NNN`. This is the same loop as batches 001–012, with Claude reviewing. A word needs at least two clues.
- [ ] **Step 3: Build the pack.** Run `make pack`, then `make test`. Expected: PASS.
- [ ] **Step 4: Measure.** Run `topic_share.py --sizes small,medium --seeds 8 --fills 4`. Target: every topic's median ≥ 30% (the spec), and at least ≥ 20% for priroda, zivotinje and hrana, which have few well-known people. Record the result in `docs/topic-share.md`, and update the word counts in `README.md`.
- [ ] **Step 5: Commit** `Add short topic words; new pack`.
- [ ] **Step 6: Ask the user before deploying.** The production bank must be refilled for the new pack with `DATABASE_URL=… make bank`, which needs their database URL.
