"""Dictionary pack: the versioned word + clue file the generator loads.

The engine builds a trie over the pack's words with per-request weights
(topic boost, difficulty), so it can check every across/down prefix and know
which word lengths are still reachable from it.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Dict, FrozenSet, List, Optional, Tuple

from .cells import ALPHABET, TOKEN_ID

PACK_DIR = Path(__file__).resolve().parents[1] / "packs"  # backend/packs, deployed with the API


@dataclass(frozen=True)
class Word:
    id: int
    answer: str            # as written, e.g. "LJUBLJANA"
    cells: Tuple[str, ...]  # one entry per grid cell
    tokens: Tuple[int, ...]
    topics: FrozenSet[str]
    band: int              # 1 common, 2 medium, 3 rare
    clues: Tuple[str, ...]
    filler: bool           # abbreviations, symbols, codes: capped per puzzle
    # difficulty -> clues written for that level (lexicon words); empty for older entries
    clues_by_level: Dict[str, Tuple[str, ...]] = field(default_factory=dict, hash=False, compare=False)
    # parallel to `clues`: the topic a clue is bound to, or None (usable anywhere);
    # empty means every clue is unbound
    clue_topics: Tuple[Optional[str], ...] = field(default=(), hash=False, compare=False)
    # several-word answers (RADOVATI SE): cell indexes where a later word starts
    breaks: Tuple[int, ...] = field(default=(), hash=False, compare=False)


def clue_fits(ct: Optional[str], topic: Optional[str],
              fills: Optional[Dict[str, FrozenSet[str]]] = None) -> bool:
    """Can a clue bound to `ct` (None: unbound) be shown in a puzzle on `topic`?"""
    return topic is None or ct is None or ct == topic or topic in (fills or {}).get(ct, ())


def usable(word: Word, topic: Optional[str],
           fills: Optional[Dict[str, FrozenSet[str]]] = None) -> bool:
    """Can `word` appear in a puzzle on `topic`? A word whose clues are all bound to
    other topics (a chemical symbol, a musician's initials) stays out of this one,
    unless it belongs to a hidden category that fills this topic (`fills`).
    General puzzles (topic None) use every word."""
    if topic is None or not word.clue_topics:
        return True
    return any(clue_fits(ct, topic, fills) for ct in word.clue_topics)


@dataclass
class Topic:
    slug: str
    name: str
    description: str
    # hidden: a category players cannot choose (Književnost); its topic-bound clues
    # fill puzzles of the topics in fills_in, and general puzzles
    hidden: bool = False
    fills_in: Tuple[str, ...] = ()


@dataclass
class Pack:
    version: str
    language: str
    topics: List[Topic]
    words: List[Word]
    by_cells: Dict[Tuple[str, ...], Word] = field(default_factory=dict)
    # word id -> weight factor; special editions use it to favour letters their
    # fixed solution needs (F, H). Empty for published packs.
    boost: Dict[int, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.by_cells = {w.cells: w for w in self.words}

    @property
    def choosable(self) -> List[Topic]:
        """Topics a player can pick."""
        return [t for t in self.topics if not t.hidden]

    @property
    def fills(self) -> Dict[str, FrozenSet[str]]:
        """Hidden category -> puzzle topics its bound clues may appear in."""
        return {t.slug: frozenset(t.fills_in) for t in self.topics if t.hidden}

    def topic(self, slug: str) -> Optional[Topic]:
        return next((t for t in self.topics if t.slug == slug), None)

    def topic_counts(self) -> Dict[str, int]:
        counts: Dict[str, int] = {t.slug: 0 for t in self.topics}
        for w in self.words:
            for t in w.topics:
                if t in counts:
                    counts[t] += 1
        return counts


def load_pack(path: Path) -> Pack:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    words = [
        Word(
            id=w["id"],
            answer=w["answer"],
            cells=tuple(w["cells"]),
            tokens=tuple(TOKEN_ID[c] for c in w["cells"]),
            topics=frozenset(w.get("topics", [])),
            band=int(w.get("band", 1)),
            clues=tuple(w["clues"]),
            filler=bool(w.get("filler", False)),
            clues_by_level={k: tuple(v) for k, v in w.get("clues_by_level", {}).items()},
            clue_topics=tuple(w.get("clue_topics", ())),
            breaks=tuple(w.get("breaks", ())),
        )
        for w in raw["words"]
    ]
    topics = [Topic(t["slug"], t["name"], t.get("description", ""), bool(t.get("hidden", False)),
                    tuple(t.get("fillsIn", ()))) for t in raw["topics"]]
    return Pack(raw["version"], raw["language"], topics, words)


@lru_cache(maxsize=8)
def load_pack_version(version: str) -> Pack:
    return load_pack(PACK_DIR / f"{version}.json")


def latest_pack_version(language: str = "bs") -> str:
    files = sorted(PACK_DIR.glob(f"{language}-*.json"), key=lambda p: int(p.stem.split("-")[-1]))
    if not files:
        raise FileNotFoundError(f"no dictionary pack for '{language}' in {PACK_DIR}")
    return files[-1].stem


# --------------------------------------------------------------------- trie

class Node:
    __slots__ = ("children", "word", "mask", "weight")

    def __init__(self) -> None:
        self.children: Dict[int, "Node"] = {}
        self.word: int = -1      # word id when a word ends here
        self.mask: int = 0       # bit k set: a word of total length k ends in this subtree
        self.weight: float = 0.0  # summed word weight in this subtree


class Trie:
    def __init__(self, words: List[Word], weights: Dict[int, float]) -> None:
        self.root = Node()
        self.words = {w.id: w for w in words}
        for w in words:
            wt = weights.get(w.id, 0.0)
            if wt <= 0:
                continue
            n = self.root
            bit = 1 << len(w.tokens)
            n.mask |= bit
            n.weight += wt
            for t in w.tokens:
                n = n.children.setdefault(t, Node())
                n.mask |= bit
                n.weight += wt
            n.word = w.id


# Difficulty: how much each frequency band is weighted.
BAND_WEIGHT = {
    "easy": {1: 1.0, 2: 0.25, 3: 0.03},
    "medium": {1: 1.0, 2: 0.7, 3: 0.3},
    "hard": {1: 0.7, 2: 1.0, 3: 1.0},
}
TOPIC_BOOST = 40.0
FILLER_WEIGHT = 0.10  # abbreviations, symbols, codes: last resort (0.35 until 2026-12-04)
# Short answers fit anywhere, so the search would overuse them.
LENGTH_WEIGHT = {2: 0.08, 3: 0.5}


def word_weights(pack: Pack, topic: Optional[str], difficulty: str,
                 topic_boost: float = TOPIC_BOOST) -> Dict[int, float]:
    bands = BAND_WEIGHT[difficulty]
    fills = pack.fills
    out: Dict[int, float] = {}
    for w in pack.words:
        if not usable(w, topic, fills):
            out[w.id] = 0.0  # the trie skips it
            continue
        wt = bands.get(w.band, 0.3)
        wt *= LENGTH_WEIGHT.get(len(w.tokens), 1.0)
        if w.filler:
            wt *= FILLER_WEIGHT
        if topic and topic in w.topics:
            wt *= topic_boost
        out[w.id] = wt * pack.boost.get(w.id, 1.0)
    return out


_trie_cache: Dict[Tuple[str, Optional[str], str], Trie] = {}


def trie_for(pack: Pack, topic: Optional[str], difficulty: str) -> Trie:
    key = (pack.version, topic, difficulty)
    trie = _trie_cache.get(key)
    if trie is None:
        trie = Trie(pack.words, word_weights(pack, topic, difficulty))
        _trie_cache[key] = trie
    return trie


__all__ = ["ALPHABET", "Pack", "Word", "Topic", "Trie", "Node", "load_pack",
           "load_pack_version", "latest_pack_version", "trie_for", "word_weights"]
