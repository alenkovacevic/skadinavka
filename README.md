# Skandinavka

**Bosnian Scandinavian crosswords, generated on demand.** Pick a topic, a size and a difficulty, and get a new puzzle in seconds. Solve it in the browser or print it.

*Bosanska skandinavka po vašem izboru: nova mreža svaki put, u pregledniku ili na papiru.*

[![Play](https://img.shields.io/badge/play-skandinavka.com-2b59c3)](https://www.skandinavka.com)
[![Code: GPL-2.0](https://img.shields.io/badge/code-GPL--2.0-blue)](LICENSE)
[![Data: CC BY-SA 4.0](https://img.shields.io/badge/data-CC%20BY--SA%204.0-lightgrey)](data/LICENSE.md)

![A 13×10 puzzle on the Bosnia and Herzegovina topic](docs/screenshots/puzzle.png)

## What is a skandinavka?

A *skandinavka* (Scandinavian crossword, or arrow-word) has no separate list of clues. The clues are written in the grid itself, and a small arrow shows where each answer runs, across or down. Some letters are numbered: read in order, they spell a hidden solution word.

Most skandinavke come from a magazine with a fixed set of puzzles. This project builds a new one each time, from a Bosnian word list, around the topic you choose.

## Features

**Choosing a puzzle**
- 8 topics plus general vocabulary: geography, Bosnia and Herzegovina, sport, music, animals, food and drink, nature, science.
- 3 sizes, all portrait: 9×10, 10×13 and 12×16.
- 3 difficulties. Difficulty sets how common the answer words are, and each level has its own clues where they exist.
- An optional hidden solution word.

**Solving**
- Type, move with the arrow keys, and switch direction with Space or Tab.
- On a phone, a clue bar and an on-screen keyboard.
- Check or reveal a letter, a word or the whole grid. A timer runs, and progress is saved in the browser.
- Share a puzzle by link, or print it on A4 with the answer key on page 2.
- Report a wrong clue. A clue reported three times is hidden until someone checks it.
- Dark mode, and a clue list for screen readers.

**Written for Bosnian**
- LJ, NJ and DŽ each fill one cell, as in printed Bosnian crosswords. Typing L then J in a digraph cell gives LJ.
- Answers come from a Bosnian word list (*kahva*, *historija*, *sedmica*), filtered against Croatian-only and Serbian-only forms.

![Home page: choose topic, size and difficulty](docs/screenshots/home.png)

## How it works

```mermaid
flowchart LR
  S["Open sources<br/>hrLex · srLex · bsWaC · Hunspell bs_BA"] --> L["Bosnian lexicon<br/>41,807 candidates"]
  L --> C["Clues<br/>hand-written + AI-drafted, reviewed"]
  C --> P["Word pack bs-7<br/>7,204 answers"]
  P --> E["Grid engine<br/>backend/skandi"]
  E --> A["FastAPI<br/>bank of ready puzzles"]
  A --> W["React player<br/>web/"]
```

**The word pack.** `backend/tools/import_lexicon.py` builds the lexicon from open Croatian and Serbian lexicons, a 287-million-word Bosnian web corpus, and the Bosnian spell checker. Only words the Bosnian spell checker accepts, or common Bosnian words missing from the other two lexicons, become answers. Clues are checked automatically: at most 40 characters, the answer never appears inside its own clue, and no characters from outside the Bosnian alphabet. They are also reviewed by hand in batches. The current pack, `bs-7`, has 7,204 clued answers, and about 4,450 of them have a separate clue for each difficulty. 964 of them are long words (7–11 letters) clued by hand for the grid engine below. It also has about 390 people per topic: their initials (`MS` — *Meša Selimović*) and names, each checked against Wikipedia. Clues can be bound to a topic, so a chemical symbol or a musician's initials only appear in their own topic's puzzles.

**The grid engine** (`backend/skandi/generator.py` and `wordfill.py`) fills whole words, and lets the layout follow the words:

1. It starts from a sparse layout: about 8 % of the cells inside the frame are clue cells, spread over the rows and columns.
2. Whole answers go into the slots, the slot with the fewest fitting words first. Each placed word narrows the words that can still cross it.
3. When a slot runs out of words, a clue cell is added inside it, where the pieces left over have the most words to choose from, and the fill starts again.
4. Budgets count search steps, not seconds, so the same seed and options always give the same puzzle. Several complete grids are compared, and the one with the most on-topic answers, the fewest two-letter answers and fillers, the fewest clue cells and the longest answers is kept.

It also enforces the usual skandinavka rules: clue cells only in the frame and inside the grid, at most two clues per cell, every letter part of a word, no repeated answers, and a title area in the corner.

**Serving.** Generation takes about 1.5 s for a small grid, 2 s for a medium one and 2.6 s for a large one (means; nine in ten within 1.8, 2.4 and 3.2 s). So the API serves puzzles built ahead of time from a *bank* in Postgres, and builds a puzzle live only when the bank for those options is empty. A scheduled job refills the bank every hour. Locally, the same idea runs in memory with worker processes.

## Quick start

You need Python 3.9 or newer, Node.js 20 or newer, and `make`.

```bash
make setup   # virtualenv, Python packages, npm install
make test    # backend tests + web type-check
make serve   # build the web app and serve app + API on http://127.0.0.1:8000
```

For development, run the API and the Vite dev server in two terminals. Vite on :5173 proxies `/api` to :8000.

```bash
make dev-api
make dev-web
```

| Command | What it does |
| --- | --- |
| `make pack` | Rebuild the word pack from `data/bs` into `backend/packs/bs-N.json` |
| `make bank` | Fill the ready-puzzle bank. Uses `DATABASE_URL` if set, else local SQLite. `PER_KEY=8` by default |
| `make sources` | Download the open word sources into `data/sources/` (about 2.1 GB, not in git) |
| `make lexicon` | Rebuild `data/bs/lexicon.tsv` from those sources (about 6 minutes) |

## API

| Method and path | Purpose |
| --- | --- |
| `GET /api/topics?lang=bs` | Topics, sizes and difficulties of the current pack |
| `POST /api/puzzles` | Ask for a puzzle `{topic, size, difficulty, solution}`. Returns `{status: "ready", code}`, or `{status: "pending", jobId}` locally |
| `GET /api/jobs/{jobId}` | Status of a live build (local pool mode) |
| `GET /api/puzzles/{code}` | The puzzle: grid, clues, encoded answers, solution cells |
| `POST /api/reports` | Report a clue |
| `GET /api/health` | Pack version and how many puzzles are ready |
| `POST /api/internal/refill` | Refill the bank. Called by the schedule and needs `Authorization: Bearer $CRON_SECRET` |

## Deploying to Vercel

`vercel.json` deploys two services, the FastAPI backend and the Vite frontend, in the Frankfurt region (`fra1`). It also defines an hourly `refill-bank` schedule.

| Variable | Where it comes from |
| --- | --- |
| `DATABASE_URL` | Set automatically when you connect a Neon Postgres database (Vercel Marketplace) |
| `CRON_SECRET` | A random string of 16+ characters. Without it the refill route is switched off |
| `SKANDI_BANK_PER_KEY` | Optional. Ready puzzles per option combination (default 8) |
| `SKANDI_LIVE_LIMIT` | Optional. Live builds per client per hour (default 30) |

After the first deploy, and after each new word pack, fill the bank once from your machine with `DATABASE_URL=… make bank`. 162 option combinations × 5 puzzles take about 4 minutes. `GET /api/health` shows the count.

## Project layout

```
backend/
  skandi/          grid engine: digraph cells, pack + trie, generator, puzzle JSON, validator
  api/             FastAPI app, puzzle bank (Postgres), local worker pool, storage
  packs/           built word packs (bs-N.json); the API loads the newest
  tools/           lexicon import, pack build, clue review scripts
  tests/           engine, API and bank tests
web/src/           React + TypeScript player
data/bs/           topic word lists, Bosnian lexicon, clues and review batches
spec/              product spec
```

## Status and roadmap

This is a working first version, live at [skandinavka.com](https://www.skandinavka.com). The [product spec](spec/Skandinavka%20generator%20%E2%80%94%20product%20spec.md) sets the targets.

| Target from the spec | Now (pack `bs-5`, banked puzzles, median of 8 per topic) |
| --- | --- |
| ≥ 30 % on-topic answers in a topic puzzle | Geografija, Nauka, Muzika, Sport, BiH 31–42 % · Životinje 27–29 % · Priroda 22–25 % · Hrana 18–21 % |
| ≤ 15 % two-letter answers | about 20–25 %, many of them on-topic initials |
| ≥ 90 % of clues pass human review | Ongoing, in batches (`data/bs/reviewed/`) |

Puzzle quality depends mostly on how many words have reviewed clues. Next:

- [ ] Write and review clues for more of the 41,807-word lexicon, especially topic words
- [ ] Make the engine's next-row check incremental, so large grids build faster
- [ ] Server-side PDF with a QR code back to the online puzzle
- [ ] An admin page for reported clues
- [ ] More topics (the spec asks for 10–15)
- [ ] Ekavian and Cyrillic variants

## Contributing

Bug reports, clue corrections and pull requests are welcome.

- **A wrong or unclear clue:** use *Prijavi pogrešan trag* (report a wrong clue) under the clue in the player, or open an issue with the puzzle code and the clue.
- **Code:** run `make test` before opening a pull request.

## Licence and attribution

- **Code** is licensed under the [GNU General Public License v2.0](LICENSE).
- **Word lists and packs** (`data/` and `backend/packs/`) are licensed under [CC BY-SA 4.0](data/LICENSE.md), because they are derived from these sources:

| Source | Used for | Licence |
| --- | --- | --- |
| [hrLex 1.3](https://www.clarin.si/repository/xmlui/handle/11356/1232), [srLex 1.3](https://www.clarin.si/repository/xmlui/handle/11356/1233) (CLARIN.SI) | Base forms, word classes, frequencies | CC BY-SA 4.0 |
| [bsWaC 1.1](https://www.clarin.si/repository/xmlui/handle/11356/1062), Bosnian web corpus | Bosnian word frequencies and Bosnian-specific words | CC BY-SA 4.0 |
| [bs_BA Hunspell dictionary](https://github.com/ebukva/bs_BA) | Deciding which words are Bosnian (used as a filter, not redistributed) | LGPL |
