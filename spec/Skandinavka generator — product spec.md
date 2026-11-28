# Skandinavka generator — product spec

Nov 25, 2026 · @Alen

## Overview

A free public website where anyone picks a topic (geography, sport, music, a holiday…) and gets a fresh Scandinavian crossword (skandinavka) in seconds. They can solve it in the browser or download a print-ready PDF. The engine is the existing Python prototype. It is fed by a word database built from Hunspell and Wiktionary, with clues written by an LLM offline and checked before use.

**Goals**

- A topic puzzle in under 5 seconds, at magazine quality: no repeated words, clues that fit their cells, a hidden solution word.
- At least 30% of the answers in a topic puzzle come from the chosen topic. The rest is general vocabulary.
- The same puzzle works in two places: an interactive player (desktop and phone) and an A4 PDF with a separate answer key.
- Launch in Bosnian/Croatian/Serbian (Latin script). The design allows more languages and Cyrillic later.

**Non-goals for v1**

- No user accounts, social features or leaderboards.
- No free-text topics: users choose from a curated list. Custom topics come in a later phase.
- No real photos of people in the photo cell (image rights). The cell is used for a topic illustration or the title.
- No live LLM calls while a user waits. Every clue is generated and checked ahead of time.

## Users and use cases

The main user solves for fun. Teachers and event organisers are the second group: they need a themed puzzle they can print.

| User | What they want | What it means for the product |
| --- | --- | --- |
| Casual solver | A new puzzle every day on a topic they like, on the phone or on paper | Fast generation, good mobile player, “new puzzle” button, progress kept in the browser |
| Senior / print solver | A large, clear puzzle to solve with a pen | A4 PDF with large type, answer key on a separate page, high contrast |
| Teacher | A puzzle about this week’s lesson (e.g. Rivers of BiH, Animals in German) | Topic + difficulty choice, PDF for class, later: their own word list |
| Event organiser | A themed puzzle for a wedding, club newsletter or mosque/community event | Custom title, own words (later phase), printable |
| Publisher (later, B2B) | Ready-to-print puzzles in their house style | Batch export, layout templates, licence terms |

## User flow

A user reaches a playable puzzle in two clicks, with no sign-up.

&#91;embedded content: user flow · topic to puzzle page to play, PDF or share\]

Most requests are served from the ready pool; live generation is the fallback. The puzzle page offers the three outputs side by side, and finishing a puzzle leads straight to a new one.

## Functional requirements

The MVP is one language, curated topics, the web player and PDF export. Everything that needs accounts or free text waits.

| Area | MVP (v1) | Later |
| --- | --- | --- |
| Topics | 10–15 curated topics + “General”; a topic page with a short description | Subtopics; user-typed topics (LLM builds a word list, then review); a teacher’s own word list |
| Puzzle options | Size (small 10×9, medium 13×10, large 16×12), difficulty (easy / medium / hard), on/off hidden solution word | Custom title, photo/illustration slot, shape templates, “no abbreviations” mode |
| Generation | Server picks a ready puzzle from a pre-generated pool; falls back to live generation | Daily puzzle per topic; batch of 10 for a teacher |
| Language | Bosnian/Croatian/Serbian, Latin script, LJ/NJ/DŽ as one cell | Ijekavian/ekavian switch, Serbian Cyrillic, German, English |
| Online play | Type in cells, switch direction, on-screen keyboard with LJ/NJ/DŽ keys, check letter/word/grid, reveal, timer, progress saved in the browser | Accounts, history, streaks, shared results |
| PDF | A4 puzzle page + answer key page, print-friendly greyscale | Booklets (several puzzles), large-print, Letter size, publisher templates |
| Sharing | Every puzzle has a short link (same seed = same puzzle) | Embed widget for other sites |
| Quality | “Report this clue” on every clue | Review dashboard, clue voting |
| Admin | Internal page to review flagged clues and block words | Topic editor, statistics |

## Word and clue pipeline

The word database decides the product's quality, so it is built offline as a versioned “dictionary pack” that the generator loads. The target for v1 is 30,000–60,000 answers with checked clues. The prototype has about 1,100.

**Sources**

| Source | Used for | Note |
| --- | --- | --- |
| Hunspell dictionaries (bs\_BA, hr\_HR, sr-Latn) | Base list of valid words and spelling | Gives no meanings and little part-of-speech info |
| Wiktionary (Serbo-Croatian entries, via a JSON extract such as kaikki.org) | Lemma, part of speech, topical categories, meanings as context for the LLM | CC BY-SA: use definitions only as input, never copy them as clues (see Licensing) |
| Wikidata | Topic entities: countries, capitals, rivers, mountains, athletes, writers, chemical elements | CC0, and its facts are used to check clues automatically |
| Word-frequency list | Difficulty: common words for “easy”, rare ones for “hard” | Licence to verify before use |
| Hand-made lists | Fillers: chemical symbols, car codes, solmisation notes, pronouns and prepositions | Short words make the grid fillable; capped per puzzle |

**Steps**

1. **Collect and normalise.** Merge the sources and keep only crossword-friendly forms: nouns in the nominative, verbs in the infinitive, adjectives in the masculine form, proper nouns from Wikidata. Remove anything over 15 cells.
2. **Tokenise.** Split each word into cells: LJ, NJ and DŽ are one cell. Words where they are not digraphs (nadživjeti, injekcija, konjunkcija) are found with prefix rules and the Wiktionary hyphenation, then marked by hand.
3. **Variants.** Store ijekavian and ekavian forms (rijeka/reka) as one entry with two spellings, so one puzzle can stay consistent.
4. **Tag topics.** Every word gets 0–n topics from a fixed list. Wiktionary categories and Wikidata classes give a first tag; an LLM classifies the rest and returns a confidence score.
5. **Write clues (LLM, batch).** For each word the LLM gets the lemma, part of speech, meanings and topic, and writes 3 clues: easy, medium and hard. Rules: at most 40 characters, no answer or word from the same root, newspaper crossword style. The model and prompt version are stored with each clue.
6. **Check automatically.** Length and forbidden-root check, profanity list, and a “solve test”: a second LLM call gets only the clue, the length and two letters and must reach the same answer. Facts about places and people are compared with Wikidata.
7. **Review.** Flagged clues, plus a random 2% sample, go to a review queue. User reports from the site feed the same queue.
8. **Publish a pack.** A versioned file per language: answers, cells, topics, frequency band, clues per difficulty. The generator loads the pack; a new pack never changes puzzles that were already shared.

## Generator engine

The prototype's algorithm stays: it fills the grid cell by cell, row by row, checks every prefix across and down against a trie, and restarts with a new random seed when it gets stuck. With a 1,100-word list it fills a 16×12 grid with a photo area in about 1–2 seconds. A large pack should make that faster.

**Rules a finished grid must meet**

- The top row and left column hold clues or blank cells. A clue cell holds at most two clues: the upper one for the word to the right, the lower one for the word going down.
- Every letter belongs to at least one word of 2 or more cells. Every clue cell starts at least one word.
- No answer appears twice. A fixed area (photo, title) has only clue cells to its right and below it.
- The digraphs LJ, NJ and DŽ use one cell.

**What is new compared with the prototype**

| Change | Why | How |
| --- | --- | --- |
| Topic weighting | At least 30% of answers should be on topic | Topic words get a higher score when the engine picks a letter; the grid is rejected and retried below the target share |
| Filler cap | Too many 2-letter abbreviations look cheap | Count of 2-letter answers capped (e.g. 15% of words) and rejected above it |
| Difficulty | Easy and hard puzzles feel different | Easy: frequent words + easy clues; hard: rare words allowed + hard clues |
| Hidden solution word | Classic final reward | Pick a topic word whose letters are all in the grid; number its cells |
| Seed and pack version | Shared links must show the same puzzle forever | Store seed + pack version + options; the grid JSON is also saved |
| Speed | Users should not wait | Keep a pool of ready puzzles per topic × size × difficulty; refill it in the background |
| Clue-cell layout | Real magazines fit 2 clues per cell cleanly | Choose the clue that fits best; shorter clue variant when text would go below 6 pt |

**Performance targets**

- Pool hit: puzzle shown in under 1 second.
- Live generation (pool empty): p95 under 5 seconds for 16×12. Past 10 seconds, show a smaller size or a puzzle from a neighbouring topic.
- Engine language: Python is fine for the worker in v1. If it is too slow, port the core loop to Rust or Go; the rules and data stay the same.

## Online player and PDF export

Both outputs are drawn from one puzzle JSON (grid, clue cells, clue texts, solution cells), so the screen and paper always match. The browser draws it as SVG; the server turns the same SVG into PDF.

**Online player**

- **Input.** Tap or click a cell to select it and its word; tap again or press Space to switch direction. Typing moves to the next cell; Backspace goes back. Arrow keys move freely.
- **Digraphs.** The on-screen keyboard has LJ, NJ and DŽ keys. On a physical keyboard, L then J in the same cell becomes LJ when the answer cell is a digraph cell; otherwise J moves on to the next cell.
- **Phone.** The grid fits the width and can be zoomed. The active clue is shown in a bar above the keyboard so the small text in the clue cells never has to be read at full size.
- **Help.** Check letter / word / grid (wrong letters turn red), reveal letter / word, and show the solution. A timer can be hidden.
- **Saving.** Progress is stored in the browser (localStorage) per puzzle link. No account is needed.
- **Finish.** A finished grid shows the solution word, the time, and buttons for “new puzzle on this topic” and “print”.
- **Answers.** The answers come with the puzzle so checking works offline. They are lightly encoded (not secret), since the only person cheated is the solver.
- **Accessibility.** Full keyboard use, a clue list for screen readers (“Right from row 3, column 5: Rijeka kroz Mostar, 7 letters”), and sufficient contrast.

**PDF export**

- A4 portrait, 10 mm margins. Page 1 is the puzzle, page 2 is the answer key at a smaller size.
- Clue text at least 6 pt, letters in the answer key about 14 pt. Greyscale only, so any printer works.
- The footer has the site name, the puzzle link as a QR code (to check answers online) and the puzzle number.
- Rendering happens on the server (SVG to PDF with librsvg or WeasyPrint) so fonts and the digraph cells look the same on every device. The file is cached per puzzle.
- Later: several puzzles in one booklet, a large-print mode, US Letter.

## Architecture

The system has two halves that only meet in the dictionary pack: the online half serves puzzles, the offline half builds and checks words and clues.

&#91;embedded content: architecture · online serving and offline data pipeline\]

A user request never waits for the LLM. Generators load the newest pack, keep a pool of ready puzzles per topic, size and difficulty, and take live jobs when the pool is empty.

**Tech stack**

| Part | Choice | Why |
| --- | --- | --- |
| Frontend | React + TypeScript (Vite), SVG grid | Fast on phones; the same SVG is reused for PDF |
| API | Python, FastAPI | Same language as the generator, so engine code is shared |
| Generator | Python worker (prototype code), Rust/Go port only if needed | Already works; measure first |
| Queue | Redis (e.g. RQ or Celery) | Simple jobs: generate, refill pool, render PDF |
| Database | PostgreSQL | Puzzles, topics, reports, word and clue tables |
| Storage | S3-compatible (e.g. Hetzner Object Storage or MinIO) | PDFs and dictionary packs |
| PDF | librsvg or WeasyPrint in a container | Same fonts everywhere |
| Hosting | Docker on an EU VPS (e.g. Hetzner), GitHub Actions CI/CD | Low cost, GDPR, matches existing DevOps skills |

**Data model (main tables)**

| Table | Key fields |
| --- | --- |
| `word` | id, language, spelling (ijek./ek.), cells (tokens), lemma, part of speech, frequency band, status |
| `clue` | id, word\_id, text, difficulty, source (LLM/human), model + prompt version, status, report count |
| `topic` | id, slug, names per language, parent\_id |
| `word_topic` | word\_id, topic\_id, confidence |
| `pack` | version, language, created\_at, word count, file location |
| `puzzle` | id, short code, pack version, seed, options (size, difficulty, topic), grid JSON, created\_at |
| `report` | id, puzzle\_id, clue\_id, reason, created\_at, handled |

**API (v1)**

| Method and path | Does |
| --- | --- |
| `GET /api/topics?lang=bs` | List topics with names and puzzle counts |
| `POST /api/puzzles` | Body: language, topic, size, difficulty. Returns a puzzle from the pool, or a job id if it is being generated |
| `GET /api/jobs/{id}` | Status of a live generation (the client polls every second) |
| `GET /api/puzzles/{code}` | Puzzle JSON: grid, clue cells, clue texts, encoded answers, solution cells |
| `GET /api/puzzles/{code}/pdf?variant=puzzle\|key` | A4 PDF, cached |
| `POST /api/reports` | Report a clue (puzzle code, clue id, reason) |

## Non-functional requirements

The site must be cheap to run, because LLM costs happen once, offline, and serving a puzzle is only a database read.

| Area | Requirement |
| --- | --- |
| Performance | Pool hit < 1 s; live generation p95 < 5 s (16×12); PDF < 2 s after the first render, then cached |
| Availability | 99.5% is enough for v1; the player keeps working offline once a puzzle is loaded |
| Cost | No LLM call per user request. LLM spend only in the batch pipeline, budgeted per pack version |
| Abuse | Rate limit live generation and PDF per IP (e.g. 30 per hour); pool puzzles are unlimited |
| Privacy (GDPR) | No accounts and no tracking cookies in v1; privacy-friendly analytics (e.g. Plausible or self-hosted Umami); hosting in the EU |
| Content safety | Blocklist for offensive words and clues; no real people's photos; “report clue” on every clue |
| Clue accuracy | Factual clues checked against Wikidata; reported clues hidden after 3 reports until reviewed |
| Security | Admin pages behind SSO or a VPN; dependencies scanned in CI; no user uploads in v1 |

**Licensing (to confirm with a lawyer before launch)**

- **Wiktionary** text is CC BY-SA. Meanings go to the LLM as context only and clues are written from scratch, so no definition is copied. Keep attribution on an About page anyway, and confirm this reading is safe.
- **Hunspell dictionaries** come under different open licences per language (GPL/LGPL/MPL family). Using them as a word list on a server is normally fine; confirm each one.
- **Wikidata** is CC0, so it can be used freely.
- **LLM output**: check the provider's terms allow publishing and selling the clues (relevant for a later B2B offer).
- **Puzzle look**: the skandinavka format is generic. Do not copy a magazine's name, logo or exact layout.

## Roadmap and open questions

The data comes first: the site launches only when a reviewed dictionary pack exists.

&#91;embedded content: roadmap · 4 phases, 3 gates\]

Gate to Phase 1: at least 90% of clues in a 500-clue sample pass review, and 16×12 topic puzzles generate in under 5 seconds. Gate to Phase 2: public launch with all MVP items from Functional requirements. Gate to Phase 3: usage shows which topics and features people want.

**Open questions**

- [ ] Name and domain for the site (for .ba, .hr and .at, or one neutral domain?)
- [ ] One BCS site with a variant switch, or separate Bosnian, Croatian and Serbian editions?
- [ ] Which LLM for clue writing and for the solve test, and what is the budget per pack?
- [ ] Licence check: Wiktionary as LLM input, each Hunspell dictionary, the frequency list, the LLM provider's terms.
- [ ] Business model: free with light ads, a paid print/teacher tier, or B2B puzzles for publishers?
- [ ] What goes in the photo area: a topic illustration (e.g. from Wikimedia Commons, with attribution), the title, or nothing?
- [ ] Who reviews clues before launch, and how many hours that takes.
