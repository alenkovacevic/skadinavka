#!/usr/bin/env python3
"""Write crossword clues with a local model (Qwen 3.6 served by colibri) and check them.

Every clue must pass:
  - the pack builder's rules (<= 40 characters, no answer or same-root word,
    BCS Latin letters only), and
  - the Bosnian spell checker: every word in the clue must be valid Bosnian
    (catches ekavian forms like "nameštaj" and stray Cyrillic letters).
The model may also reject a word (not Bosnian, wrong base form, unsuitable).

Results go to data/bs/local_clues.tsv, appended after every batch, so the run
can be stopped (Ctrl+C) and started again: words already done are skipped.

Usage:
  python backend/tools/local_clues.py --sample --limit 100   # trial on sample words
  python backend/tools/local_clues.py --sample               # the 500 sample words
  python backend/tools/local_clues.py                        # every ready lexicon word
Options: --url http://127.0.0.1:8001 --model qwen3.6-colibri --batch 10 --parallel 4
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "backend" / "tools"))

from build_pack import clue_problems  # noqa: E402
from skandi.cells import display  # noqa: E402

OUT = ROOT / "data" / "bs" / "local_clues.tsv"
LEXICON = ROOT / "data" / "bs" / "lexicon.tsv"
SAMPLE = ROOT / "data" / "bs" / "clue_sample" / "words.tsv"
HUNSPELL = ROOT / "data" / "sources" / "hunspell_bs" / "bs_BA"
LEVELS = ("easy", "medium", "hard")
POS_BS = {"noun": "imenica", "verb": "glagol", "adj": "pridjev", "adv": "prilog", "num": "broj"}

SYSTEM = """Ti si urednik skandinavki na bosanskom jeziku (ijekavica, latinica).
Za svaku riječ napiši tri traga: lako, srednje, teško.

Pravila:
- najviše 40 znakova po tragu, bez tačke na kraju
- trag NE smije sadržavati traženu riječ ni riječ istog korijena (za PREŽIVJETI ne "ostati živ")
- samo bosanski standard i ijekavica: namještaj, mlijeko, hljeb, historija, sedmica, hiljada, kahva
- nikad ekavica (mleko, nameštaj), nikad ćirilica
- činjenice moraju biti tačne; ako nisi siguran, napiši opći opis
- odbij riječ ako nije bosanska (npr. hrvatska: žlica, tjedan, kruh), ako nije osnovni oblik
  (npr. TALENTOVANA, KREATORA) ili ako je neprikladna za porodičnu zagonetku
- množina u nominativu je dozvoljena (STOLOVI, FRULAŠI): trag tada opisuje više njih

Odgovori SAMO redovima ovog oblika, jedan red po riječi, bez ikakvog drugog teksta:
RIJEČ|ok|lako|srednje|teško
RIJEČ|odbij|razlog

Primjeri:
KLUPA|ok|Sjedalo u parku|Đačko sjedalo|Rezervni igrači sjede na njoj
NAFTA|ok|Crno zlato|Sirovina za benzin|Fosilno gorivo
GOVORNIK|ok|Onaj za mikrofonom na skupu|Orator|Retoričar
ŽLICA|odbij|hrvatska riječ, bosanski: kašika
KREATORA|odbij|nije osnovni oblik"""


def load_words(sample: bool, words_file: str = "") -> list:
    if words_file:
        rows = csv.DictReader(open(words_file, encoding="utf-8"), delimiter="\t")
        return [{"answer": r["answer"], "pos": r["pos"].split("|")[0], "topics": r.get("topics", "")} for r in rows]
    if sample:
        rows = list(csv.DictReader(open(SAMPLE, encoding="utf-8"), delimiter="\t"))
        return [{"answer": r["answer"], "pos": r["pos"].split("|")[0]} for r in rows]
    rows = csv.DictReader(open(LEXICON, encoding="utf-8"), delimiter="\t")
    return [{"answer": r["answer"], "pos": r["pos"].split("|")[0]} for r in rows if not r["review"]]


def done_answers() -> set:
    if not OUT.exists():
        return set()
    with OUT.open(encoding="utf-8") as f:
        return {line.split("\t", 1)[0] for line in f if line.strip() and not line.startswith("answer\t")}


def ask(url: str, model: str, words: list) -> str:
    def describe(w):
        bits = [POS_BS.get(w["pos"], w["pos"])]
        if w.get("topics"):
            bits.append("tema: " + w["topics"].replace(",", ", "))
        return f"{w['answer']} ({'; '.join(bits)})"
    listing = "\n".join(describe(w) for w in words)
    body = {
        "model": model, "temperature": 0.3, "max_tokens": 120 * len(words),
        "messages": [{"role": "system", "content": SYSTEM},
                     {"role": "user", "content": f"Riječi:\n{listing}\n/no_think"}],
        "chat_template_kwargs": {"enable_thinking": False},
    }
    req = urllib.request.Request(url.rstrip("/") + "/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=900) as resp:
        return json.load(resp)["choices"][0]["message"]["content"]


WORD_RE = re.compile(r"[A-Za-zČĆŽŠĐčćžšđ]+")


def spell_problems(text: str, bs) -> list:
    bad = []
    for w in WORD_RE.findall(text):
        if len(w) > 1 and w[0].isupper() and w[1:].islower() and text.find(w) > 0:
            continue                    # a capitalised name mid-clue; the spell checker lacks most names
        if not (bs.lookup(w) or bs.lookup(w.lower())):
            bad.append(w)
    if re.search(r"[\u0400-\u04FF]", text):
        bad.append("Cyrillic letter")
    return bad


def check(answer: str, clue: str, bs) -> list:
    problems = [msg for _sev, msg in clue_problems(answer, clue)]
    bad = spell_problems(clue, bs)
    if bad:
        problems.append("not Bosnian spelling: " + ", ".join(bad))
    return problems


def parse(reply: str, wanted: set) -> dict:
    out = {}
    for line in reply.splitlines():
        parts = [p.strip() for p in line.strip().strip("`").split("|")]
        if len(parts) < 2:
            continue
        try:
            ans = display(parts[0])
        except Exception:
            continue
        if ans not in wanted:
            continue
        if parts[1].lower() == "ok" and len(parts) >= 5:
            out[ans] = ("ok", parts[2:5])
        elif parts[1].lower().startswith("odbij"):
            out[ans] = ("rejected", [" ".join(parts[2:])])
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8001")
    ap.add_argument("--model", default="qwen3.6-colibri")
    ap.add_argument("--batch", type=int, default=10)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--sample", action="store_true")
    ap.add_argument("--parallel", type=int, default=4, help="requests at once (colibri --kv-slots)")
    ap.add_argument("--words", default="", help="TSV with answer, pos[, topics] columns")
    a = ap.parse_args()

    from spylls.hunspell import Dictionary
    bs = Dictionary.from_files(str(HUNSPELL))

    done = done_answers()
    todo = [w for w in load_words(a.sample, a.words) if w["answer"] not in done]
    if a.limit:
        todo = todo[: a.limit]
    if not OUT.exists():
        OUT.write_text("answer\tstatus\teasy\tmedium\thard\tnote\n", encoding="utf-8")
    print(f"{len(done)} words already done, {len(todo)} to go", flush=True)

    def request(batch):
        try:
            return ask(a.url, a.model, batch)
        except Exception as e:  # server busy or restarted: stop cleanly, resume later
            return e

    batches = [todo[i:i + a.batch] for i in range(0, len(todo), a.batch)]
    t0, sent = time.time(), 0
    stats = {"words": 0, "clues_ok": 0, "clues_failed": 0, "rejected": 0, "no_answer": 0}
    with ThreadPoolExecutor(a.parallel) as ex:
        for w0 in range(0, len(batches), a.parallel):
            window = batches[w0:w0 + a.parallel]
            replies = list(ex.map(request, window))
            stop = False
            for batch, reply in zip(window, replies):
                if isinstance(reply, Exception):
                    print(f"request failed ({reply}); stopping. Run again to continue.", flush=True)
                    stop = True
                    continue
                got = parse(reply, {w["answer"] for w in batch})
                with OUT.open("a", encoding="utf-8") as f:
                    for w in batch:
                        ans = w["answer"]
                        stats["words"] += 1
                        if ans not in got:
                            stats["no_answer"] += 1
                            continue               # not written: retried on the next run
                        status, vals = got[ans]
                        if status == "rejected":
                            stats["rejected"] += 1
                            f.write(f"{ans}\trejected\t\t\t\t{vals[0]}\n")
                            continue
                        kept, notes = [], []
                        for level, clue in zip(LEVELS, vals):
                            probs = check(ans, clue, bs)
                            if probs:
                                stats["clues_failed"] += 1
                                notes.append(f"{level}: {clue} [{'; '.join(probs)}]")
                                kept.append("")
                            else:
                                stats["clues_ok"] += 1
                                kept.append(clue)
                        f.write(f"{ans}\tok\t{kept[0]}\t{kept[1]}\t{kept[2]}\t{' | '.join(notes)}\n")
                sent += len(batch)
            rate = sent / max(1e-9, time.time() - t0)
            print(f"{sent:>6}/{len(todo)} words  {stats}  {rate:.2f} words/s  "
                  f"~{(len(todo) - sent) / max(rate, 1e-9) / 3600:.1f} h left", flush=True)
            if stop:
                break

    total = stats["clues_ok"] + stats["clues_failed"]
    if total:
        print(f"\nclues passing all checks: {stats['clues_ok']}/{total} ({stats['clues_ok'] / total:.0%})")
    print(f"results in {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
