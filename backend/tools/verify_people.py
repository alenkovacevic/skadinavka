#!/usr/bin/env python3
"""People per topic: rules for initials and name answers, and a fact check against Wikipedia.

data/bs/ljudi/<topic>.txt, one line per answer:
    ANSWER;clue;band;Wikipedia title
    MS;Meša Selimović;1;Meša Selimović               initials: first cell of first and last name,
                                                     the clue is the full name
    MEŠA;Ime pisca Selimovića;1;Meša Selimović       a name: one word of the title

Every clue in these files is bound to the file's topic, so a musician never shows up
in a science puzzle.

The CLI fetches each title's intro (bs, then hr, sr, en Wikipedia; 20 titles per request) and writes
data/bs/ljudi/verify.tsv (answer, clue, title, lang, found, extract) so each clue can
be checked against the article. Summaries are cached in data/bs/ljudi/.cache.json.

Usage: python backend/tools/verify_people.py [--topic bih]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional, Sequence

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from skandi.cells import CellError, to_cells  # noqa: E402

LJUDI = ROOT / "data" / "bs" / "ljudi"
LANGS = ("bs", "hr", "sr", "en")
USER_AGENT = "skandinavka-verify/1.0"


# Generation suffixes that are not the surname: "Johann Strauss mlađi"
SUFFIXES = {"mlađi", "stariji", "ml.", "st.", "jr.", "sr.", "ii", "iii"}


def _name_words(title: str) -> List[str]:
    plain = re.sub(r"\([^)]*\)", " ", title)  # "Mak Dizdar (pjesnik)" -> "Mak Dizdar"
    return [w for w in re.split(r"[\s\-]+", plain) if w and w.lower() not in SUFFIXES]


def full_name(title: str) -> str:
    """The clue of an initials answer: the title without a disambiguation
    ("Alexandre Dumas (otac)" -> "Alexandre Dumas")."""
    return " ".join(re.sub(r"\([^)]*\)", " ", title).split())


def _first_cell(word: str) -> str:
    """First grid cell of a word; only its first letters must be BCS ("Presley" -> "P")."""
    try:
        return to_cells(word[:2])[0]   # a digraph start: Lj, Nj, Dž
    except CellError:
        return to_cells(word[:1])[0]


def initials(name: str) -> List[str]:
    """First cell of the first and of the last word: "Ljubomir Simović" -> ["LJ", "S"]."""
    words = _name_words(name)
    return [_first_cell(words[0]), _first_cell(words[-1])] if words else []


def person_problems(cells: Sequence[str], clue: str, title: str) -> List[str]:
    """Why a people line is wrong; empty if it is fine."""
    if not title:
        return ["no Wikipedia title"]
    cells = list(cells)
    if len(cells) == 2:
        out = []
        try:
            expected = initials(title)
        except CellError as e:
            return [f"cannot take initials of {title}: {e}"]
        if cells != expected:
            out.append(f"{''.join(cells)} are not the initials of {title}")
        if clue != full_name(title):
            out.append(f'an initials clue is the full name "{full_name(title)}"')
        return out
    words = []
    for w in _name_words(title):
        try:
            words.append(to_cells(w))
        except CellError:
            continue
    if cells not in words:
        return [f"{''.join(cells)} is not a word of the name {title}"]
    return []


def read_lines(topic: Optional[str] = None, root: Path = LJUDI) -> List[Dict[str, str]]:
    rows = []
    for path in sorted(root.glob("*.txt")):
        if topic and path.stem != topic:
            continue
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = [p.strip() for p in line.split(";")] + ["", "", ""]
            rows.append({"topic": path.stem, "where": f"{path.name}:{n}", "answer": parts[0],
                         "clue": parts[1], "band": parts[2], "title": parts[3]})
    return rows


BATCH = 20          # the extracts API returns at most 20 intro extracts per request
PAUSE = 1.0         # seconds between requests
RETRIES = 6


def map_batch(resp: Dict, titles: List[str]) -> Dict[str, Optional[str]]:
    """Intro extract per requested title (None: no article), following the API's
    title normalisation and redirects."""
    q = resp.get("query", {})
    hop = {d["from"]: d["to"] for d in q.get("normalized", []) + q.get("redirects", [])}
    pages = {p["title"]: (None if p.get("missing") or p.get("invalid") else p.get("extract") or "")
             for p in q.get("pages", [])}
    out = {}
    for t in titles:
        cur = t
        for _ in range(3):
            if cur in pages:
                break
            cur = hop.get(cur, cur)
        out[t] = pages.get(cur)
    return out


def fetch_batch(lang: str, titles: List[str]) -> Dict[str, Optional[str]]:
    """One MediaWiki API request for up to BATCH titles; waits and retries on 429/503."""
    params = {"action": "query", "prop": "extracts", "exintro": "1", "explaintext": "1",
              "exlimit": "max", "redirects": "1", "format": "json", "formatversion": "2",
              "titles": "|".join(titles)}
    url = f"https://{lang}.wikipedia.org/w/api.php?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(RETRIES):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return map_batch(json.load(r), titles)
        except urllib.error.HTTPError as e:
            if e.code not in (429, 503) or attempt == RETRIES - 1:
                raise
            wait = e.headers.get("Retry-After") if e.headers else None
            time.sleep(float(wait) if wait and wait.isdigit() else 2.0 ** (attempt + 1))
    raise RuntimeError("unreachable")


def summaries(titles: List[str], cache_path: Path) -> Dict[str, Dict[str, str]]:
    """Intro extract per title from the first language that has an article."""
    cache = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.exists() else {}
    todo = [t for t in titles if t not in cache or not cache[t]["lang"]]
    for lang in LANGS:
        for i in range(0, len(todo), BATCH):
            chunk = todo[i:i + BATCH]
            for t, text in fetch_batch(lang, chunk).items():
                if text is not None:
                    cache[t] = {"lang": lang, "extract": text}
            time.sleep(PAUSE)
        todo = [t for t in todo if t not in cache]
        cache_path.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
    for t in todo:
        cache[t] = {"lang": "", "extract": ""}
    cache_path.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
    return cache


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--topic", default="")
    args = ap.parse_args()
    rows = read_lines(args.topic or None)
    titles = sorted({r["title"] for r in rows if r["title"]})
    cache = summaries(titles, LJUDI / ".cache.json")
    out = LJUDI / "verify.tsv"
    missing = 0
    with out.open("w", encoding="utf-8") as f:
        f.write("answer\tclue\ttitle\tlang\tfound\textract\n")
        for r in rows:
            hit = cache.get(r["title"], {"lang": "", "extract": ""})
            found = bool(hit["lang"])
            missing += not found
            extract = " ".join(hit["extract"].split())[:300]
            f.write(f"{r['answer']}\t{r['clue']}\t{r['title']}\t{hit['lang']}\t{int(found)}\t{extract}\n")
    print(f"wrote {out.relative_to(ROOT)}: {len(rows)} lines, {len(titles)} people, {missing} lines without an article")


if __name__ == "__main__":
    main()
