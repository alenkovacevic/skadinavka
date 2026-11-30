# Topic share

How many answers in a topic puzzle come from the chosen topic. The spec asks for at least 30%.
Measured with `backend/tools/topic_share.py` (seeds 0–7 per row; medium difficulty).

- **share**: median share of on-topic answers; **min**: the lowest of the 8
- **2-letter**: median count of 2-letter answers
- **off-topic**: median count of answers that should not appear in this topic (e.g. a chemical symbol in Muzika)
- **s/puzzle**: build time on a laptop

## bs-3 baseline (2026-11-30)

| topic | size | share (median) | min | 2-letter | off-topic | s/puzzle | failed |
|---|---|---|---|---|---|---|---|
| geografija | small | 21% | 16% | 8 | 0 | 0.6 | 0 |
| bih | small | 11% | 7% | 10 | 0 | 0.5 | 0 |
| sport | small | 17% | 7% | 10 | 0 | 0.4 | 0 |
| muzika | small | 10% | 7% | 9 | 0 | 0.5 | 0 |
| zivotinje | small | 18% | 14% | 10 | 0 | 0.8 | 0 |
| hrana | small | 14% | 3% | 8 | 0 | 0.5 | 0 |
| priroda | small | 19% | 16% | 9 | 0 | 0.5 | 0 |
| nauka | small | 14% | 7% | 9 | 0 | 0.7 | 0 |
| geografija | medium | 22% | 18% | 12 | 0 | 1.6 | 0 |
| bih | medium | 14% | 8% | 12 | 0 | 2.2 | 0 |
| sport | medium | 15% | 10% | 14 | 0 | 1.6 | 0 |
| muzika | medium | 9% | 5% | 14 | 0 | 1.6 | 0 |
| zivotinje | medium | 17% | 5% | 13 | 0 | 2.1 | 0 |
| hrana | medium | 13% | 8% | 12 | 0 | 0.9 | 0 |
| priroda | medium | 17% | 11% | 14 | 0 | 1.3 | 0 |
| nauka | medium | 15% | 8% | 12 | 0 | 3.0 | 0 |

## bs-4: fillers bound to their topic (2026-11-30)

Chemical symbols and units → Nauka, solmization notes → Muzika, internet domains and car plates → Geografija; they no longer appear in other topics. Measured with live settings (2 fills). Times are high because the test suite ran at the same time.

| topic | size | share (median) | min | 2-letter | off-topic | s/puzzle | failed |
|---|---|---|---|---|---|---|---|
| geografija | small | 35% | 22% | 8 | 0 | 0.5 | 0 |
| bih | small | 15% | 7% | 6 | 0 | 0.8 | 0 |
| sport | small | 17% | 14% | 8 | 0 | 1.1 | 0 |
| muzika | small | 19% | 6% | 6 | 0 | 0.9 | 0 |
| zivotinje | small | 18% | 12% | 6 | 0 | 1.2 | 0 |
| hrana | small | 12% | 4% | 6 | 0 | 1.0 | 0 |
| priroda | small | 20% | 10% | 6 | 0 | 1.0 | 0 |
| nauka | small | 35% | 29% | 8 | 0 | 0.7 | 0 |
| geografija | medium | 36% | 30% | 14 | 0 | 4.0 | 0 |
| bih | medium | 12% | 3% | 8 | 0 | 8.1 | 0 |
| sport | medium | 16% | 8% | 9 | 0 | 7.7 | 0 |
| muzika | medium | 17% | 12% | 8 | 0 | 9.1 | 0 |
| zivotinje | medium | 20% | 14% | 8 | 0 | 5.6 | 0 |
| hrana | medium | 11% | 6% | 8 | 0 | 6.3 | 0 |
| priroda | medium | 16% | 8% | 10 | 0 | 6.6 | 0 |
| nauka | medium | 33% | 28% | 13 | 0 | 3.3 | 0 |

## bs-5: people per topic (2026-11-30)

`data/bs/ljudi/*.txt`: initials (clue: the full name, "Meša Selimović" → MS) and first or last names of people from the topic, each checked against its Wikipedia article. 349 people written, 344 kept.

Bank settings (4 fills compared):

| topic | size | share (median) | min | 2-letter | off-topic | s/puzzle | failed |
|---|---|---|---|---|---|---|---|
| geografija | small | 37% | 32% | 7 | 0 | 1.5 | 0 |
| bih | small | 33% | 21% | 8 | 0 | 1.1 | 0 |
| sport | small | 28% | 21% | 6 | 0 | 1.5 | 0 |
| muzika | small | 33% | 26% | 8 | 0 | 1.7 | 0 |
| zivotinje | small | 18% | 7% | 6 | 0 | 1.9 | 0 |
| hrana | small | 13% | 7% | 4 | 0 | 1.2 | 0 |
| priroda | small | 19% | 15% | 6 | 0 | 1.4 | 0 |
| nauka | small | 40% | 37% | 8 | 0 | 2.1 | 0 |
| geografija | medium | 39% | 32% | 13 | 0 | 5.2 | 0 |
| bih | medium | 32% | 23% | 12 | 0 | 5.0 | 0 |
| sport | medium | 29% | 24% | 11 | 0 | 5.5 | 0 |
| muzika | medium | 32% | 27% | 12 | 0 | 4.0 | 0 |
| zivotinje | medium | 20% | 15% | 6 | 0 | 14.8 | 0 |
| hrana | medium | 15% | 6% | 8 | 0 | 16.6 | 0 |
| priroda | medium | 13% | 8% | 8 | 0 | 18.2 | 0 |
| nauka | medium | 39% | 28% | 11 | 0 | 2.8 | 0 |

Live settings (2 fills), medium. Hrana and Priroda take more than 6 s, so the bank keeps 8 puzzles per option instead of 5 and live builds stay rare:

| topic | size | share (median) | min | 2-letter | off-topic | s/puzzle | failed |
|---|---|---|---|---|---|---|---|
| geografija | medium | 38% | 32% | 12 | 0 | 2.2 | 0 |
| bih | medium | 32% | 21% | 12 | 0 | 3.2 | 0 |
| sport | medium | 29% | 22% | 10 | 0 | 2.0 | 0 |
| muzika | medium | 28% | 18% | 12 | 0 | 2.3 | 0 |
| zivotinje | medium | 19% | 12% | 8 | 0 | 5.6 | 0 |
| hrana | medium | 11% | 5% | 8 | 0 | 6.3 | 0 |
| priroda | medium | 12% | 8% | 9 | 0 | 8.3 | 0 |
| nauka | medium | 38% | 28% | 14 | 0 | 1.5 | 0 |

Životinje, Hrana and Priroda have almost no people and lost their off-topic fillers; they need short topic words (next step).

## bs-5 + topic tags and people for Životinje, Hrana, Priroda

Most short words for these topics were already in the pack; what they lacked were on-topic 2-letter answers. Added 68 topic tags on existing words (`data/bs/topic_tags.tsv`) and 41 people (zoologists, chefs, naturalists).

Bank settings (4 fills):

| topic | size | share (median) | min | 2-letter | off-topic | s/puzzle | failed |
|---|---|---|---|---|---|---|---|
| zivotinje | small | 28% | 21% | 8 | 0 | 1.0 | 0 |
| hrana | small | 23% | 13% | 7 | 0 | 2.4 | 0 |
| priroda | small | 23% | 19% | 6 | 0 | 1.8 | 0 |
| zivotinje | medium | 24% | 14% | 8 | 0 | 12.2 | 0 |
| hrana | medium | 20% | 11% | 8 | 0 | 16.1 | 0 |
| priroda | medium | 22% | 16% | 8 | 0 | 13.5 | 0 |

Live settings, medium:

| topic | size | share (median) | min | 2-letter | off-topic | s/puzzle | failed |
|---|---|---|---|---|---|---|---|
| zivotinje | medium | 23% | 14% | 8 | 0 | 6.6 | 0 |
| hrana | medium | 17% | 11% | 8 | 0 | 6.3 | 0 |
| priroda | medium | 18% | 12% | 8 | 0 | 6.2 | 0 |

## bs-5 final: 480 reviewed short topic words added (2026-11-30)

1,030 candidates (Qwen tags over the whole lexicon + hand lists) got Qwen clues; review kept 480 and dropped 547 (wrong meanings, Croatian or non-base forms; list in `data/bs/reviewed/dropped_review.txt`). Pack: 6,240 words, 13,521 clues.

Bank settings (4 fills):

| topic | size | share (median) | min | 2-letter | off-topic | s/puzzle | failed |
|---|---|---|---|---|---|---|---|
| geografija | small | 42% | 36% | 8 | 0 | 1.5 | 0 |
| bih | small | 34% | 31% | 8 | 0 | 1.1 | 0 |
| sport | small | 33% | 24% | 7 | 0 | 0.7 | 0 |
| muzika | small | 34% | 22% | 9 | 0 | 1.2 | 0 |
| zivotinje | small | 29% | 21% | 5 | 0 | 0.8 | 0 |
| hrana | small | 21% | 19% | 7 | 0 | 1.3 | 0 |
| priroda | small | 25% | 19% | 6 | 0 | 0.9 | 0 |
| nauka | small | 41% | 33% | 8 | 0 | 1.8 | 0 |
| geografija | medium | 40% | 29% | 10 | 0 | 4.3 | 0 |
| bih | medium | 31% | 15% | 10 | 0 | 3.8 | 0 |
| sport | medium | 35% | 20% | 10 | 0 | 3.5 | 0 |
| muzika | medium | 34% | 23% | 12 | 0 | 4.1 | 0 |
| zivotinje | medium | 27% | 23% | 8 | 0 | 8.6 | 0 |
| hrana | medium | 18% | 11% | 8 | 0 | 9.0 | 0 |
| priroda | medium | 22% | 13% | 8 | 0 | 7.9 | 0 |
| nauka | medium | 42% | 35% | 12 | 0 | 3.8 | 0 |

Live settings, medium (all under 6 s now):

| topic | size | share (median) | min | 2-letter | off-topic | s/puzzle | failed |
|---|---|---|---|---|---|---|---|
| geografija | medium | 42% | 38% | 14 | 0 | 2.8 | 0 |
| bih | medium | 28% | 16% | 12 | 0 | 1.5 | 0 |
| sport | medium | 29% | 20% | 10 | 0 | 1.4 | 0 |
| muzika | medium | 33% | 23% | 12 | 0 | 2.1 | 0 |
| zivotinje | medium | 26% | 21% | 8 | 0 | 3.0 | 0 |
| hrana | medium | 16% | 11% | 10 | 0 | 4.4 | 0 |
| priroda | medium | 21% | 13% | 9 | 0 | 2.9 | 0 |
| nauka | medium | 42% | 34% | 13 | 0 | 2.2 | 0 |
