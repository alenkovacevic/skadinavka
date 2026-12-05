#!/usr/bin/env python3
"""Sort lexicon words into the puzzle topics with a local model (Qwen via colibri).

Pool: the most frequent ready words of data/bs/lexicon.tsv (3-12 cells, no proper
names). The model gives each word 0-2 topic slugs from data/bs/topics.json, or
"opce" (general). Results are appended to data/bs/lexicon_topics.tsv after
every batch, so the run can be stopped and resumed.

Usage:  python backend/tools/local_topics.py [--pool 20000] [--limit N] [--batch 40] [--parallel 4]
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from skandi.cells import display  # noqa: E402

LEXICON = ROOT / "data" / "bs" / "lexicon.tsv"
TOPICS = ROOT / "data" / "bs" / "topics.json"
OUT = ROOT / "data" / "bs" / "lexicon_topics.tsv"


def system_prompt(topics: list) -> str:
    lines = "\n".join(f"- {t['slug']}: {t['name']} ({t['description']})" for t in topics)
    return f"""Svrstaj bosanske riječi u teme za skandinavke.
Teme:
{lines}
- opce: riječ ne pripada jasno nijednoj temi

Pravila:
- tema samo ako bi urednik tu riječ stavio u skandinavku na tu temu; većina riječi je "opce"
- bih SAMO za ono što je posebno bosansko: naša mjesta, jela, običaji, ljudi, institucije
  (ČEVAPI -> hrana,bih; SEVDALINKA -> muzika,bih; STEĆAK -> bih). Opće riječi (ČOVJEK, GRAD,
  ZAKON, DRŽAVA, PREDSJEDNIK, ŽIVOT) su "opce", ne bih
- priroda: biljke, životinjski svijet, krajolik, vrijeme, godišnja doba (ŠUMA, KIŠA, JESEN);
  DAN, GODINA, VRIJEME (sat) su "opce"
- nauka: brojevi i mjere samo ako su stručni pojmovi (ATOM, KISIK, TROUGAO); TRI, BROJ -> "opce"
- glagoli i prilozi su gotovo uvijek "opce" (PLIVATI -> sport; PJEVATI -> muzika su izuzeci)
Primjeri: NAFTA -> nauka; KLUPA -> opce; DRŽAVA -> geografija; GOL -> sport; RIJEKA -> geografija,priroda
Najviše dvije teme po riječi. Odgovori SAMO redovima oblika RIJEČ|tema ili RIJEČ|tema1,tema2, bez drugog teksta."""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8001")
    ap.add_argument("--model", default="qwen3.6-colibri")
    ap.add_argument("--pool", type=int, default=20000)
    ap.add_argument("--batch", type=int, default=40)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--parallel", type=int, default=4, help="requests at once (colibri --kv-slots)")
    a = ap.parse_args()

    topics = json.loads(TOPICS.read_text(encoding="utf-8"))["categories"]
    slugs = {t["slug"] for t in topics} | {"opce"}
    system = system_prompt(topics)
    pool = [r for r in csv.DictReader(open(LEXICON, encoding="utf-8"), delimiter="\t")
            if not r["review"] and r["pos"] != "propn" and 3 <= int(r["cells"]) <= 12][: a.pool]
    done = set()
    if OUT.exists():
        done = {ln.split("\t", 1)[0] for ln in OUT.read_text(encoding="utf-8").splitlines()[1:] if ln.strip()}
    else:
        OUT.write_text("answer\ttopics\n", encoding="utf-8")
    todo = [r["answer"] for r in pool if r["answer"] not in done]
    if a.limit:
        todo = todo[: a.limit]
    print(f"pool {len(pool)}, done {len(done)}, to go {len(todo)}", flush=True)

    def request(batch):
        body = {"model": a.model, "temperature": 0.1, "max_tokens": 20 * len(batch),
                "messages": [{"role": "system", "content": system},
                             {"role": "user", "content": "\n".join(batch) + "\n/no_think"}],
                "chat_template_kwargs": {"enable_thinking": False}}
        req = urllib.request.Request(a.url.rstrip("/") + "/v1/chat/completions", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=900) as resp:
                return json.load(resp)["choices"][0]["message"]["content"]
        except Exception as e:
            return e

    batches = [todo[i:i + a.batch] for i in range(0, len(todo), a.batch)]
    t0, n, sent = time.time(), 0, 0
    with ThreadPoolExecutor(a.parallel) as ex:
        for w in range(0, len(batches), a.parallel):
            window = batches[w:w + a.parallel]
            replies = list(ex.map(request, window))
            stop = False
            for batch, reply in zip(window, replies):
                if isinstance(reply, Exception):
                    print(f"request failed ({reply}); stopping. Run again to continue.", flush=True)
                    stop = True
                    continue
                wanted, got = set(batch), {}
                for line in reply.splitlines():
                    parts = [p.strip() for p in line.strip().split("|")]
                    if len(parts) != 2:
                        continue
                    try:
                        ans = display(parts[0])
                    except Exception:
                        continue
                    tags = [t.strip().lower() for t in parts[1].split(",") if t.strip().lower() in slugs]
                    if ans in wanted and tags:
                        got[ans] = [t for t in tags if t != "opce"][:2]
                with OUT.open("a", encoding="utf-8") as f:
                    for ans in batch:
                        if ans in got:
                            f.write(f"{ans}\t{','.join(got[ans])}\n")
                            n += 1
                sent += len(batch)
            rate = sent / max(1e-9, time.time() - t0)
            print(f"{sent:>6}/{len(todo)}  tagged {n}  {rate:.1f} words/s  ~{(len(todo) - sent) / max(rate, 1e-9) / 3600:.1f} h left", flush=True)
            if stop:
                break


if __name__ == "__main__":
    main()
