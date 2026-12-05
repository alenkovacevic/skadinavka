"""One-letter answers (spec 2026-12-02 part 1, on the adaptive filler).

A grid doesn't mark which single letters are answers, so one rule decides it, the
same when filling (wordfill.slots_of), reading a grid back (extract_placements) and
checking a puzzle (validate). A one-letter run is an answer only where it's needed:

* an inner clue cell that starts no word of 2+ letters clues the single letter to its
  right, else the single letter below it;
* a letter in no word of 2+ letters is clued from the clue cell on its left, else from
  the one above it.

Frame cells never need a word (they go blank), so they only clue a letter that is
in no other word.
"""
from __future__ import annotations

from typing import Callable, Dict, List, Optional, Sequence, Tuple

# Most one-letter answers per puzzle, per size.
MAX_SINGLES: Dict[str, int] = {"small": 3, "medium": 4, "large": 4}

Single = Tuple[int, str, int]   # (clue cell, "right" | "down", letter cell)


def single_answers(W: int, H: int, letter: Callable[[int], bool], clue: Callable[[int], bool],
                   inner: Callable[[int], bool], runs: Sequence[Sequence[int]]) -> Optional[List[Single]]:
    """The one-letter answers a grid needs, in cell order; None if the rule can't be met
    (a clue cell or letter nothing can fix, or two clues on one single letter).

    letter(i) / clue(i): cell kinds (clue includes frame clue cells); inner(i): a clue
    cell that must start a word; runs: the grid's words of 2+ letters as cell lists."""
    n = W * H
    covered = set()
    starts = set()
    for s in runs:
        covered.update(s)
        starts.add(s[0] - (s[1] - s[0]))
    out: Dict[int, Single] = {}

    def lone(i: int, step: int) -> bool:
        """Letter i is a run of one in this direction (step 1 across, W down)."""
        if i < 0 or i >= n or not letter(i):
            return False
        if step == 1:
            return (i % W == W - 1 or not letter(i + 1)) and (i % W == 0 or not letter(i - 1))
        return (i + W >= n or not letter(i + W)) and (i - W < 0 or not letter(i - W))

    def take(q: int, d: str, x: int) -> bool:
        if x in out:
            return out[x][0] == q and out[x][1] == d
        out[x] = (q, d, x)
        return True

    for q in range(n):
        if not inner(q) or q in starts:
            continue
        if q % W != W - 1 and lone(q + 1, 1):
            if not take(q, "right", q + 1):
                return None
        elif lone(q + W, W):
            if not take(q, "down", q + W):
                return None
        else:
            return None
    for x in range(n):
        if not letter(x) or x in covered or x in out:
            continue
        if x % W != 0 and clue(x - 1):
            take(x - 1, "right", x)
        elif x - W >= 0 and clue(x - W):
            take(x - W, "down", x)
        else:
            return None
    return [out[x] for x in sorted(out)]
