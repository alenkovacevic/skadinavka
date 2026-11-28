#!/usr/bin/env python3
"""Estimate what writing + checking clues for the whole lexicon costs on the Claude API.

Measured from the sample (data/bs/clue_sample/clues.json): share of usable words,
average clue length. Assumed (to confirm on the first real batch):
  CHARS_PER_TOKEN  BCS text with diacritics tokenises denser than English
  THINKING_FACTOR  thinking tokens per visible output token (billed as output)
Prices: Anthropic API list prices, cached 2026-11-03; Message Batches = 50% off.
"""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PRICES = {  # $ per million tokens: input, output
    "Claude Opus 5.5": (4.00, 20.00),
    "Claude Sonnet 5.5": (2.00, 10.00),
    "Claude Haiku 5.5": (0.10, 0.50),
}
BATCH_DISCOUNT = 0.5
CHARS_PER_TOKEN = (2.5, 3.5)       # pessimistic, optimistic
THINKING_FACTOR = (3.0, 1.0)       # pessimistic, optimistic (low effort)
WORDS_PER_REQUEST = 50
SYSTEM_PROMPT_TOKENS = 1500        # rules + examples, sent with every request
VERIFY_PER_REQUEST = 100           # clues per solve-test request


def main() -> None:
    sample = json.loads((ROOT / "data/bs/clue_sample/clues.json").read_text(encoding="utf-8"))
    ok = [r for r in sample if r["status"] == "ok"]
    ok_rate = len(ok) / len(sample)
    texts = [t for r in ok for t in r["clues"].values()]
    avg_clue = sum(map(len, texts)) / len(texts)
    avg_answer = sum(len(r["answer"]) for r in ok) / len(ok)
    lexicon = [r for r in csv.DictReader(open(ROOT / "data/bs/lexicon.tsv", encoding="utf-8"), delimiter="\t")
               if not r["review"]]
    words = round(len(lexicon) * ok_rate)
    clues = words * 3
    print(f"lexicon ready words {len(lexicon):,} x usable share {ok_rate:.1%} = {words:,} words, {clues:,} clues")
    print(f"sample: avg clue {avg_clue:.1f} chars, avg answer {avg_answer:.1f} chars\n")

    rows = []
    for case, i in (("optimistic", 1), ("pessimistic", 0)):
        cpt, think = CHARS_PER_TOKEN[i], THINKING_FACTOR[i]
        # generation: input = system prompt per request + word line; output = answer + 3 clues
        gen_in = (words / WORDS_PER_REQUEST) * SYSTEM_PROMPT_TOKENS + words * (avg_answer + 12) / cpt
        gen_out_visible = words * (avg_answer + 3 * avg_clue + 6) / cpt
        gen_out = gen_out_visible * (1 + think)
        # verification (solve test): clue + length + two letters in, one word out
        ver_in = (clues / VERIFY_PER_REQUEST) * 600 + clues * (avg_clue + 16) / cpt
        ver_out = clues * (avg_answer + 6) / cpt * (1 + think)
        rows.append((case, gen_in, gen_out, ver_in, ver_out))
        print(f"{case:11}: generation {gen_in/1e6:.2f}M in / {gen_out/1e6:.2f}M out tokens; "
              f"verification {ver_in/1e6:.2f}M in / {ver_out/1e6:.2f}M out")

    def cost(model, tin, tout):
        pin, pout = PRICES[model]
        return (tin * pin + tout * pout) / 1e6 * BATCH_DISCOUNT

    print("\nBatch API cost (optimistic - pessimistic):")
    for task, idx in (("write clues", (1, 2)), ("verify clues", (3, 4))):
        for model in PRICES:
            lo = cost(model, rows[0][idx[0]], rows[0][idx[1]])
            hi = cost(model, rows[1][idx[0]], rows[1][idx[1]])
            print(f"  {task:12} {model:18} ${lo:7.2f} - ${hi:7.2f}")


if __name__ == "__main__":
    main()
