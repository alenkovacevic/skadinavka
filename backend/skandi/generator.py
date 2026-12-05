"""Skandinavka grid generator.

`fill()` builds a grid with the adaptive word-level filler in `wordfill.py`
(spec docs/superpowers/specs/2026-12-03-adaptive-generator-design.md):

* a sparse start layout: a few clue cells spread over rows and columns;
* whole words go into the slots, the slot with the fewest candidate words first,
  with crossing letters checked as each word is placed;
* when a slot runs out of words, a clue cell is added inside it and the fill
  starts again;
* several complete grids are compared, and the one with the most on-topic answers,
  the fewest two-letter answers and fillers, the fewest clue cells and the longest
  answers is kept.

Grid rules: every letter is in a word of 2+ letters, every inner clue cell starts a
word, frame cells that start nothing are blank. Budgets count search nodes and
attempts, never seconds, so a seed always gives the same grid.
"""
from __future__ import annotations


import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from .cells import ALPHABET, TOKEN_ID
from .singles import MAX_SINGLES, single_answers
from .pack import Pack, Trie, trie_for

FREE_K, FRAME_K, FIXED_K = 0, 1, 2

SIZES: Dict[str, Tuple[int, int]] = {"small": (9, 10), "medium": (10, 13), "large": (12, 16)}
# Title area (rows, cols) in the top-left corner.
TITLE_AREA: Dict[str, Optional[Tuple[int, int]]] = {"small": None, "medium": (3, 4), "large": (3, 5)}
DIFFICULTIES = ("easy", "medium", "hard")



class GenerationError(RuntimeError):
    pass


@dataclass
class Options:
    size: str = "medium"
    topic: Optional[str] = None
    difficulty: str = "medium"
    solution: bool = True
    title_area: bool = True
    min_topic_share: float = 0.30
    max_two_letter_share: float = 0.15
    # cells a fixed solution needs ("HACK THE FUTURE" -> H, A, C, K, ...); grids
    # without them are discarded. Set by build_puzzle for special editions.
    letters: Tuple[str, ...] = ()

    def validate(self) -> None:
        if self.size not in SIZES:
            raise ValueError(f"size must be one of {sorted(SIZES)}")
        if self.difficulty not in DIFFICULTIES:
            raise ValueError(f"difficulty must be one of {DIFFICULTIES}")


@dataclass
class Placement:
    word_id: int
    dir: str            # "right" | "down"
    clue_row: int
    clue_col: int
    row: int            # first letter cell
    col: int
    length: int


@dataclass
class Fill:
    width: int
    height: int
    # grid[r][c]: letter token, or "#" clue, "." blank frame, "*" title area
    grid: List[List[str]]
    title_area: Optional[Tuple[int, int]]
    placements: List[Placement]
    attempts: int
    nodes: int
    topic_share: float
    two_letter_share: float
    stats: Dict[str, float] = field(default_factory=dict)


class Layout:
    def __init__(self, width: int, height: int, area: Optional[Tuple[int, int]]) -> None:
        self.W, self.H, self.area = width, height, area
        n = width * height
        kind = [FREE_K] * n
        for r in range(height):
            for c in range(width):
                if r == 0 or c == 0:
                    kind[r * width + c] = FRAME_K
        if area:
            ar, ac = area
            for r in range(ar):
                for c in range(ac):
                    kind[r * width + c] = FIXED_K
            for r in range(ar):            # column right of the area: clue cells
                kind[r * width + ac] = FRAME_K
            for c in range(ac):            # row below the area: clue cells
                kind[ar * width + c] = FRAME_K
        self.kind = kind
        # hspace[i]: free cells from i to the right before a frame/area/edge.
        hs = [0] * n
        vs = [0] * n
        for r in range(height):
            run = 0
            for c in range(width - 1, -1, -1):
                i = r * width + c
                run = run + 1 if kind[i] == FREE_K else 0
                hs[i] = run
        for c in range(width):
            run = 0
            for r in range(height - 1, -1, -1):
                i = r * width + c
                run = run + 1 if kind[i] == FREE_K else 0
                vs[i] = run
        self.hspace, self.vspace = hs, vs
        self.order = [i for i in range(n) if kind[i] == FREE_K]
        # indices k in `order` that are the last free cell of their row
        self.row_last = {k for k in range(len(self.order))
                         if k + 1 == len(self.order) or self.order[k + 1] // width != self.order[k] // width}


def extract_placements(grid: List[List[str]], pack_trie: Trie) -> Tuple[List[Placement], List[List[str]]]:
    """Read the words back out of a filled grid; frame cells that start no word become blank."""
    H, W = len(grid), len(grid[0])
    lookup = {w.tokens: w.id for w in pack_trie.words.values()}
    tok = {t: i for i, t in enumerate(ALPHABET)}
    out: List[Placement] = []
    final = [row[:] for row in grid]

    def run(r: int, c: int, dr: int, dc: int) -> List[str]:
        cells = []
        while r < H and c < W and grid[r][c] not in ("#", "*", "."):
            cells.append(grid[r][c])
            r, c = r + dr, c + dc
        return cells

    starts = set()
    runs: List[List[int]] = []
    for r in range(H):
        for c in range(W):
            if grid[r][c] != "#":
                continue
            for d, dr, dc in (("right", 0, 1), ("down", 1, 0)):
                cells = run(r + dr, c + dc, dr, dc)
                if len(cells) >= 2:
                    wid = lookup.get(tuple(tok[x] for x in cells))
                    if wid is None:
                        raise GenerationError(f"not a word at {r},{c} {d}: {''.join(cells)}")
                    out.append(Placement(wid, d, r, c, r + dr, c + dc, len(cells)))
                    starts.add(r * W + c)
                    runs.append([(r + dr * (k + 1)) * W + c + dc * (k + 1) for k in range(len(cells))])

    # one-letter answers, by the same rule the filler used (skandi/singles.py)
    def letter(i: int) -> bool:
        return grid[i // W][i % W] not in ("#", "*", ".")

    def clue(i: int) -> bool:
        return grid[i // W][i % W] == "#"

    def frame(i: int) -> bool:
        r, c = divmod(i, W)
        return r == 0 or c == 0 or grid[r][c - 1] == "*" or grid[r - 1][c] == "*"

    covered = {x for s in runs for x in s}
    if any(clue(q) and not frame(q) and q not in starts for q in range(W * H)) or \
            any(letter(i) and i not in covered for i in range(W * H)):
        singles = single_answers(W, H, letter, clue, lambda q: clue(q) and not frame(q), runs)
        if singles is None:
            raise GenerationError("grid breaks the one-letter answer rule")
        for q, d, x in singles:
            (r, c), (xr, xc) = divmod(q, W), divmod(x, W)
            wid = lookup.get((tok[grid[xr][xc]],))
            if wid is None:
                raise GenerationError(f"no one-letter answer {grid[xr][xc]} at {r},{c}")
            out.append(Placement(wid, d, r, c, xr, xc, 1))
            starts.add(q)
    for q in range(W * H):
        if clue(q) and q not in starts:
            final[q // W][q % W] = "."
    return out, final


# Per size: how many complete fills to compare, and the attempt ceiling.
# Counted in attempts, never in seconds, so a seed always gives the same grid.
SEARCH = {
    "small": {"fills": 3, "attempts": 20},
    "medium": {"fills": 3, "attempts": 20},
    "large": {"fills": 2, "attempts": 30},
}
# Hard bound on the share of 2-letter answers while searching; the spec's softer
# target is used to pick the best fill. With the adaptive filler, small 0.18 (5 per
# grid), medium 0.15 (6) and large 0.12 (8), with FILLER_WEIGHT 0.10, cut 2-letter
# answers and fillers and raise the average answer length, at no failures and ~1 s
# more for large (measured 2026-12-04; the old cell-by-cell filler needed 0.30-0.45).
SEARCH_TWO_LETTER_BOUND: Dict[str, float] = {"small": 0.18, "medium": 0.15, "large": 0.12}


def _max_two(layout: "Layout", size: str) -> int:
    expected_words = max(8, int(len(layout.order) * 0.45))
    return max(3, int(expected_words * SEARCH_TWO_LETTER_BOUND[size]))


def max_two_letters(size: str, title_area: bool = True) -> int:
    """Most 2-letter answers a grid of this size may have."""
    W, H = SIZES[size]
    return _max_two(Layout(W, H, TITLE_AREA[size] if title_area else None), size)


def _score(share: float, two_share: float, filler_share: float, opts: Options,
           clue_share: float, avg_len: float) -> float:
    s = 2.0 * min(share, opts.min_topic_share + 0.1) if opts.topic else 0.0
    s -= 1.5 * max(0.0, two_share - opts.max_two_letter_share)
    s -= 0.5 * filler_share
    s -= 2.0 * clue_share          # fewer clue cells
    s += 0.3 * (avg_len - 4.0)     # longer answers
    return s


def fill(pack: Pack, opts: Options, seed: int, fills: Optional[int] = None) -> Fill:
    """Fill a grid. Compares a few complete fills and keeps the best one:
    on-topic share first, then fewest two-letter answers and fillers.
    `fills` (the bank uses more than live generation) overrides how many complete
    fills are compared; attempts grow with it."""
    opts.validate()
    W, H = SIZES[opts.size]
    area = TITLE_AREA[opts.size] if opts.title_area else None
    layout = Layout(W, H, area)
    trie = trie_for(pack, opts.topic, opts.difficulty)
    rng = random.Random(seed)
    max_two = _max_two(layout, opts.size)
    plan = SEARCH[opts.size]
    if fills is not None:
        plan = {"fills": fills, "attempts": max(plan["attempts"], 25 * fills)}

    best: Optional[Fill] = None
    best_score = float("-inf")
    total_nodes = 0
    compared = 0
    from . import wordfill  # imported here: wordfill imports this module
    idx = wordfill.word_index(pack, opts.topic, opts.difficulty)
    # one-letter answers only if the pack has any (bs-8 on); capped per size
    max_one = MAX_SINGLES[opts.size] if 1 in idx.by_len else 0
    need: Dict[int, int] = {}
    for t in opts.letters:
        need[TOKEN_ID[t]] = need.get(TOKEN_ID[t], 0) + 1
    inner = layout.order
    for attempt in range(1, plan["attempts"] + 1):
        res = wordfill.adaptive_fill(layout, idx, rng, max_two, need, max_one)
        if res is None:
            continue
        total_nodes += res.nodes
        if need:
            have: Dict[int, int] = {}
            cells = {}
            for s, wid in zip(res.slots, res.words):
                for i, t in zip(s, idx.tokens[wid]):
                    cells[i] = t
            for t in cells.values():
                have[t] = have.get(t, 0) + 1
            if any(have.get(t, 0) < c for t, c in need.items()):
                continue
        compared += 1
        placements, grid = extract_placements(wordfill.grid_tokens(layout, res.clue, res.slots, res.words, idx), trie)
        n = len(placements)
        two = sum(1 for p in placements if p.length == 2)
        fillers = sum(1 for p in placements if trie.words[p.word_id].filler)
        on_topic = sum(1 for p in placements if opts.topic in trie.words[p.word_id].topics) if opts.topic else 0
        share, two_share, filler_share = on_topic / n, two / n, fillers / n
        clue_share = sum(1 for i in inner if grid[i // W][i % W] == "#") / len(inner)
        avg_len = sum(p.length for p in placements) / n
        result = Fill(W, H, grid, area, placements, attempt, total_nodes, share, two_share)
        result.stats = {
            "words": n,
            "fillerShare": round(filler_share, 3),
            "clueCells": sum(row.count("#") for row in grid),
            "blankCells": sum(row.count(".") for row in grid),
            "innerClueShare": round(clue_share, 3),
            "splits": res.splits,
            "oneLetter": sum(1 for p in placements if p.length == 1),
            "fillsCompared": compared,
            "meetsTopicTarget": (not opts.topic) or share >= opts.min_topic_share,
            "meetsTwoLetterTarget": two_share <= opts.max_two_letter_share,
        }
        score = _score(share, two_share, filler_share, opts, clue_share, avg_len)
        if score > best_score:
            best, best_score = result, score
        if compared >= 2 and result.stats["meetsTopicTarget"] and result.stats["meetsTwoLetterTarget"]:
            break
        if compared >= plan["fills"]:
            break
    if best is None:
        raise GenerationError(f"no fill found in {plan['attempts']} attempts")
    best.attempts, best.nodes = attempt, total_nodes
    best.stats["fillsCompared"] = compared
    return best
