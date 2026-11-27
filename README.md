# Skandinavka generator

A first vertical slice of [the product spec](spec/Skandinavka%20generator%20—%20product%20spec.md):
pick a topic, get a fresh Scandinavian crossword, solve it in the browser or print it.

```
make setup      # venv + pip + npm install
make test       # 17 engine/API tests + web type-check
make serve      # build the web app, serve app + API on http://127.0.0.1:8000
```

For development run `make dev-api` and `make dev-web` (Vite on :5173 proxies `/api` to :8000).

## What is here

| Area | Status |
| --- | --- |
| Engine (`backend/skandi`) | Fills 10×9, 13×10 and 16×12 grids to the spec's grid rules: clue cells only in the frame and inside, max two clues per cell, every letter in a word, every clue cell starts a word, no repeated answers, LJ/NJ/DŽ as one cell, title area with clue cells right of and below it. Topic weighting, difficulty (frequency bands), hidden solution word, deterministic seeds. |
| Dictionary pack (`data/bs` → `packs/bs-1.json`) | 2,044 hand-written BCS answers with clues in 8 topics plus general vocabulary and fillers. `backend/tools/build_pack.py` checks clue length (≤ 40), answers or same-root words inside clues, and non-BCS characters. |
| API (`backend/api`) | The six v1 endpoints except PDF. Ready-puzzle pool per topic × size × difficulty, refilled in worker processes; live jobs on separate workers; per-IP limit on live generation; SQLite for puzzles and reports; clues hidden after 3 reports. |
| Web player (`web/`) | Topic and option picker, SVG grid, typing/arrows/Space/Tab, on-screen keyboard with LJ/NJ/DŽ keys, L+J → LJ on a physical keyboard when the cell is a digraph, check and reveal (letter/word/all), timer, progress in localStorage, solution strip, finish screen, share link, report a clue, phone layout with clue bar and zoom, screen-reader clue list, dark mode. |
| Print | Browser print: page 1 puzzle, page 2 answer key (A4). Stand-in for the server-side PDF. |

## How the engine fills a grid

`skandi/generator.py`, short version:

1. **Rows, not cells.** For each row a randomised depth-first search lists complete rows. Each cell becomes a letter or a clue cell. A letter must keep the across word *and* the down word a prefix of some word in the trie that still fits before the edge. A clue cell must close both runs as unused words. States that cannot finish the row are memoised.
2. **Next-row check.** After every cell, a memoised walk over (column, trie node) checks that the row below can still be filled, given each column's down prefix. This is what stops the search from building dense letter blocks that no word can cross.
3. **Backtracking by rows** (3 candidate rows per level) inside a node budget, then a restart. Budgets are counted in nodes and attempts, never seconds, so seed + options + pack version always give the same puzzle.
4. **Best of N.** Small grids compare 3 complete fills, medium 2, large 1. The best one by topic share, 2-letter share and filler share is kept.

## Measured on pack `bs-1` (this Mac, single process)

| Size | Median | Max (10 runs) | Topic share | 2-letter answers | Fillers |
| --- | --- | --- | --- | --- | --- |
| Small 10×9 | 0.7 s | 1.6 s | 23 % | 30 % | 35 % |
| Medium 13×10 | 0.9 s | 3.1 s | 18 % | 30 % | 35 % |
| Large 16×12 | 1.8 s | 7.1 s | 15 % | 36 % | 36 % |

Pool hits are instant. Live large puzzles miss the spec's p95 < 5 s.

## Known gaps against the spec

- **Puzzle quality is limited by the word list.** With 2,000 words the targets of ≥ 30 % on-topic answers and ≤ 15 % 2-letter answers are **not met** (see the table). The engine reports both in `stats` (`meetsTopicTarget`, `meetsTwoLetterTarget`) and keeps the best fill. A hard 15 % cap during search made fills fail. The fix is the spec's real pipeline: a 30–60k-word pack from Hunspell, Wiktionary and Wikidata with LLM-written, checked clues.
- **Clues are unreviewed.** I wrote the starter clues by hand. They pass the automatic checks but have not had the human review the spec requires (≥ 90 % pass rate on a 500-clue sample).
- One clue per word. Separate easy/medium/hard clues, the ijekavian/ekavian switch and Cyrillic are not done.
- Not built: server-side PDF with QR code, admin review page, Postgres/Redis/S3, Docker/CI.
- Only 8 curated topics (spec: 10–15).

## Layout

```
data/bs/*.txt          source word lists, one file per topic (ANSWER;clue[;band])
packs/bs-1.json        built dictionary pack the generator loads
backend/skandi/        engine: cells (digraphs), pack + trie, generator, puzzle JSON, validator
backend/api/           FastAPI app, puzzle pool, SQLite store
backend/tools/         build_pack.py
backend/tests/         engine and API tests
web/src/               React + TypeScript player
```
