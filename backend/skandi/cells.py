"""Split BCS (Latin) words into crossword cells.

LJ, NJ and DŽ are one cell. Where those letter pairs are *not* digraphs
(nad|živjeti, in|jekcija, kon|junkcija) the source data marks the break with
a "|", which becomes a hard cell boundary.
"""
from __future__ import annotations

import unicodedata
from typing import List

# Order is the on-screen keyboard order and the token id order in the trie.
ALPHABET: List[str] = [
    "A", "B", "C", "Č", "Ć", "D", "DŽ", "Đ", "E", "F", "G", "H", "I", "J", "K",
    "L", "LJ", "M", "N", "NJ", "O", "P", "R", "S", "Š", "T", "U", "V", "Z", "Ž",
]
TOKEN_ID = {t: i for i, t in enumerate(ALPHABET)}
DIGRAPHS = {"LJ", "NJ", "DŽ"}
_SINGLE = {t for t in ALPHABET if len(t) == 1}

# Unicode single-codepoint digraph letters, sometimes found in old data.
_LIGATURES = {
    "Ǆ": "DŽ", "ǅ": "DŽ", "ǆ": "DŽ",
    "Ǉ": "LJ", "ǈ": "LJ", "ǉ": "LJ",
    "Ǌ": "NJ", "ǋ": "NJ", "ǌ": "NJ",
}

# Words where LJ/NJ/DŽ span a morpheme boundary. Applied when the source
# line has no explicit "|" marker.
NON_DIGRAPH = {
    "NADŽIVJETI": "NAD|ŽIVJETI",
    "PODŽUPAN": "POD|ŽUPAN",
    "INJEKCIJA": "IN|JEKCIJA",
    "KONJUNKCIJA": "KON|JUNKCIJA",
    "KONJUNKTURA": "KON|JUNKTURA",
    "TANJUG": "TAN|JUG",
}


class CellError(ValueError):
    pass


def normalise(word: str) -> str:
    w = unicodedata.normalize("NFC", word.strip())
    for lig, rep in _LIGATURES.items():
        w = w.replace(lig, rep)
    return w.upper()


def to_cells(word: str) -> List[str]:
    """'Ljubljana' -> ['LJ','U','B','LJ','A','N','A']; 'nad|živjeti' keeps D and Ž apart.
    An answer of several words ('radovati se') fills the cells of its words in a row."""
    cells: List[str] = []
    for part in normalise(word).split():
        cells += _word_cells(part, word)
    return cells


def word_breaks(word: str) -> List[int]:
    """Cell indexes where a later word of a several-word answer starts: 'radovati se' -> [8]."""
    out, n = [], 0
    for part in normalise(word).split()[:-1]:
        n += len(_word_cells(part, word))
        out.append(n)
    return out


def _word_cells(w: str, word: str) -> List[str]:
    if "|" not in w:
        w = NON_DIGRAPH.get(w, w)
    cells: List[str] = []
    for part in w.split("|"):
        i = 0
        while i < len(part):
            pair = part[i:i + 2]
            if pair in DIGRAPHS:
                cells.append(pair)
                i += 2
                continue
            ch = part[i]
            if ch not in _SINGLE:
                raise CellError(f"{word!r}: '{ch}' is not a BCS Latin letter")
            cells.append(ch)
            i += 1
    return cells


def display(word: str) -> str:
    """The answer as it is written, without the '|' markers ('RADOVATI SE' keeps one space)."""
    return " ".join(normalise(word).replace("|", "").split())
