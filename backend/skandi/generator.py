"""Skandinavka grid filler.

The grid is filled cell by cell, row by row. Each free cell becomes either a
letter or a clue cell:

* a letter must keep both the across run and the down run a prefix of some
  word that still fits before the next edge (checked with the trie's length
  masks);
* a clue cell ends the across run to its left and the down run above it, so
  both must be complete, unused words (or single letters covered the other
  way);
* a clue cell must start at least one word: the one to its right or the one
  below it. Frame cells (top row, left column, border of the title area) may
  stay blank instead.

Search is depth-first with backtracking inside a node budget; when the
budget runs out the filler restarts with the same RNG stream. Nothing depends
on wall-clock time, so a seed always gives the same grid.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

from .cells import ALPHABET
from .pack import Node, Pack, Trie, trie_for

EMPTY, CLUE, FRAME, FIXED = -1, -2, -3, -4
FREE_K, FRAME_K, FIXED_K = 0, 1, 2

SIZES: Dict[str, Tuple[int, int]] = {"small": (10, 9), "medium": (13, 10), "large": (16, 12)}
# Title area (rows, cols) in the top-left corner.
TITLE_AREA: Dict[str, Optional[Tuple[int, int]]] = {"small": None, "medium": (3, 4), "large": (3, 5)}
DIFFICULTIES = ("easy", "medium", "hard")

TARGET_CLUE_DENSITY = 0.25
TWO_LETTER_CLUE_FACTOR = 0.2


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


class _Abort(Exception):
    pass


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


def _viable(mask: int, length: int, space: int) -> bool:
    """Some word of total length in [length, space] continues this prefix."""
    if space < length:
        return False
    return ((mask >> length) & ((1 << (space - length + 1)) - 1)) != 0


class Filler:
    def __init__(self, layout: Layout, trie: Trie, rng: random.Random, budget: int,
                 max_two: int, topic: Optional[str] = None) -> None:
        self.lay = layout
        self.topic = topic
        self.trie = trie
        self.rng = rng
        self.budget = budget
        self.max_two = max_two
        self.word_len = {wid: len(w.tokens) for wid, w in trie.words.items()}

    # -- public ---------------------------------------------------------
    def run(self) -> bool:
        lay = self.lay
        n = lay.W * lay.H
        self.g = [FRAME if k == FRAME_K else FIXED if k == FIXED_K else EMPTY for k in lay.kind]
        self.hnode: List[Optional[Node]] = [None] * n
        self.vnode: List[Optional[Node]] = [None] * n
        self.hlen = [0] * n
        self.vlen = [0] * n
        self.need_v = [False] * n      # across 1-run: the down run must reach 2+
        self.needs_down = [False] * n  # clue with no across word: must start a down word
        self.used: Set[int] = set()
        self.n_two = 0
        self.n_clue = 0
        self.nodes = 0
        self.done = False
        self._dead = Node()
        rows: Dict[int, List[int]] = {}
        for i in lay.order:
            rows.setdefault(i // lay.W, []).append(i)
        self.rows = [rows[r] for r in sorted(rows)]
        self.index_of = {i: k for k, i in enumerate(lay.order)}
        ok = self._solve(0)
        self.done = True
        return ok

    # -- search ---------------------------------------------------------
    ROW_TRIES = 3

    def _solve(self, ri: int) -> bool:
        """Fill row ri, then the rows below; a few candidate rows per level."""
        if ri == len(self.rows):
            self.done = True
            return True
        gen = self._row_solutions(ri)
        tries = 0
        try:
            for _ in gen:
                if self._solve(ri + 1):
                    return True
                tries += 1
                if tries >= self.ROW_TRIES:
                    break
        finally:
            if not self.done:
                gen.close()
        return False

    def _row_solutions(self, ri: int):
        """Yield each valid completion of one row (state is applied while yielded).

        Randomised DFS over the row's cells. States from which the row cannot
        be completed are memoised by (position, across trie node, run length).
        """
        lay, W, g, root = self.lay, self.lay.W, self.g, self.trie.root
        cells = self.rows[ri]
        r = cells[0] // W
        fail: Set[Tuple[int, int, int]] = set()
        found = [0]

        def rec(pos: int):
            if pos == len(cells):
                if r + 1 < lay.H and not self._row_feasible(r + 1, W - 1):
                    return
                found[0] += 1
                yield True
                return
            self.nodes += 1
            if self.nodes > self.budget:
                raise _Abort()
            i = cells[pos]
            left, up = i - 1, i - W
            if g[left] >= 0:
                hn, L0 = self.hnode[left], self.hlen[left]
            else:
                hn, L0 = root, 0
            key = (pos, id(hn), L0)
            if key in fail:
                return
            before = found[0]
            if g[up] >= 0:
                vn, V0 = self.vnode[up], self.vlen[up]
            else:
                vn, V0 = root, 0
            M = lay.hspace[i - L0]
            Mv = lay.vspace[i - V0 * W]
            cands = self._letter_candidates(hn, L0, M, vn, V0, Mv)
            p_clue = self._clue_probability(i, L0, V0, hn, vn, self.index_of[i])
            moves: List = [("L", cd) for cd in cands]
            clue_move = ("C", None)
            if self.rng.random() < p_clue:
                moves.insert(0, clue_move)
            else:
                moves.append(clue_move)
            for kind, cd in moves:
                if kind == "L":
                    t, hc, vc = cd
                    info = self._place_letter(i, t, hc, L0 + 1, M, vc, V0 + 1, Mv)
                else:
                    info = self._place_clue(i, hn, L0, vn, V0)
                if info is None:
                    continue
                if r + 1 < lay.H and not self._row_feasible(r + 1, i % W):
                    self._unplace(i, info)
                    continue
                try:
                    yield from rec(pos + 1)
                finally:
                    if not self.done:
                        self._unplace(i, info)
            if found[0] == before:
                fail.add(key)

        yield from rec(0)

    def _letter_candidates(self, hn: Optional[Node], L0: int, M: int,
                           vn: Optional[Node], V0: int, Mv: int):
        if (L0 > 0 and hn is None) or (V0 > 0 and vn is None):
            return []
        L, Lv = L0 + 1, V0 + 1
        hch, vch = hn.children, vn.children
        if L0 > 0 and V0 > 0:
            keys = hch.keys() & vch.keys()
        elif L0 > 0:
            keys = hch.keys()
        elif V0 > 0:
            keys = vch.keys()
        else:
            keys = range(len(ALPHABET))
        used = self.used
        out = []
        for t in keys:
            hc = hch.get(t)
            if hc is not None and not _viable(hc.mask, L, M):
                hc = None
            if hc is None and L0 > 0:
                continue
            vc = vch.get(t)
            if vc is not None and not _viable(vc.mask, Lv, Mv):
                vc = None
            if vc is None and V0 > 0:
                continue
            if hc is None and vc is None:
                continue
            if L == M and L >= 2 and (hc.word < 0 or hc.word in used):
                continue
            if Lv == Mv and Lv >= 2 and (vc.word < 0 or vc.word in used):
                continue
            hw = hc.weight if hc is not None else -1.0
            vw = vc.weight if vc is not None else -1.0
            out.append([t, hc, vc, hw, vw])
        if not out:
            return out
        # A side with no live word (single-letter run) gets a small weight
        # relative to the live candidates on that side.
        for side in (3, 4):
            live = [c[side] for c in out if c[side] > 0]
            floor = (min(live) * 0.05) if live else 1.0
            for c in out:
                if c[side] <= 0:
                    c[side] = floor
        rnd = self.rng.random
        keyed = [((rnd() ** (1.0 / (c[3] * c[4]))), c[0], c[1], c[2]) for c in out]
        keyed.sort(key=lambda x: x[0], reverse=True)
        return [(t, hc, vc) for _, t, hc, vc in keyed]

    # -- lookahead ------------------------------------------------------
    _ANY = object()

    def _column_domain(self, j: int, memo):
        """Letters allowed at cell j by the down run above it (row above is complete).

        Returns a dict token -> node, or _ANY when the cell above is a clue/frame.
        """
        d = memo.get(j)
        if d is not None:
            return d
        lay, W = self.lay, self.lay.W
        u = j - W
        if self.g[u] >= 0:
            vn = self.vnode[u]
            if vn is None:
                d = {}
            else:
                L = self.vlen[u] + 1
                Mv = lay.vspace[u - (self.vlen[u] - 1) * W]
                d = {t: ch for t, ch in vn.children.items()
                     if _viable(ch.mask, L, Mv) and (L < Mv or ch.word >= 0)}
        else:
            d = self._ANY
        memo[j] = d
        return d

    def _clue_allowed(self, j: int) -> bool:
        """Could a clue cell go at j as far as the down run above is concerned?"""
        lay, W = self.lay, self.lay.W
        if lay.kind[j] != FREE_K:
            return False
        u = j - W
        if self.g[u] >= 0:
            vl = self.vlen[u]
            if vl == 1:
                return not self.need_v[u]
            vn = self.vnode[u]
            return vn is not None and vn.word >= 0 and vn.word not in self.used
        if lay.kind[u] == FREE_K and self.needs_down[u]:
            return False
        return True

    def _row_feasible(self, r: int, upto: int) -> bool:
        """Can columns 1..upto of row r still be filled, given row r-1 up to `upto`?"""
        return self._line_feasible(r, 1, self.trie.root, 0, False, upto)

    def _line_feasible(self, r: int, c0: int, node0: Node, L0: int, need0: bool,
                       upto: int) -> bool:
        """Can row r be filled from column c0 to `upto`, starting with an across
        run in state (node0, L0)? need0: the run's clue cell needs it to reach 2+.

        A memoised walk over (column, trie node) that respects each column's
        allowed letters (from the down runs above), where clue cells may go,
        and the edge rules.
        """
        lay, W = self.lay, self.lay.W
        root, dead, used, g = self.trie.root, self._dead, self.used, self.g
        dom_memo: dict = {}
        memo: Dict[Tuple[int, int, bool], bool] = {}
        budget = [3000]
        all_tokens = range(len(ALPHABET))

        def can_end(node: Node, L: int, c: int, need2: bool) -> bool:
            if L >= 2:
                return node.word >= 0 and node.word not in used
            if need2:
                return False
            if L == 1:  # single letter: must be covered by a down word
                x = r * W + c - 1
                return g[x - W] >= 0 or lay.vspace[x] > 1
            return True

        def owner_needs_right(j: int) -> bool:
            below = j + W
            return not (below < len(g) and lay.kind[below] == FREE_K and lay.vspace[below] >= 2)

        def rec(c: int, node: Node, L: int, need2: bool) -> bool:
            if c == W:
                return can_end(node, L, c, need2)
            if c > upto:
                return True
            j = r * W + c
            if lay.kind[j] != FREE_K:
                return can_end(node, L, c, need2) and rec(c + 1, root, 0, False)
            key = (c, id(node), need2)
            hit = memo.get(key)
            if hit is not None:
                return hit
            budget[0] -= 1
            if budget[0] < 0:
                return True
            res = False
            if can_end(node, L, c, need2) and self._clue_allowed(j):
                res = rec(c + 1, root, 0, owner_needs_right(j))
            if not res:
                dom = self._column_domain(j, dom_memo)
                M = lay.hspace[j - L]
                if L == 0:
                    tokens = all_tokens if dom is self._ANY else dom.keys()
                    for t in tokens:
                        ch = root.children.get(t)
                        if ch is None or not _viable(ch.mask, 1, M):
                            ch = dead
                        if rec(c + 1, ch, 1, need2):
                            res = True
                            break
                else:
                    for t, ch in node.children.items():
                        if dom is not self._ANY and t not in dom:
                            continue
                        if _viable(ch.mask, L + 1, M) and rec(c + 1, ch, L + 1, need2):
                            res = True
                            break
            memo[key] = res
            return res

        return rec(c0, node0, L0, need0)

    def _clue_probability(self, i: int, L0: int, V0: int, hn: Optional[Node],
                          vn: Optional[Node], k: int) -> float:
        W = self.lay.W
        r, c = divmod(i, W)
        if L0 == 0:
            p = 0.02 if c == 1 else 0.05
        elif L0 == 1:
            p = 0.12
        elif hn is not None and hn.word >= 0 and hn.word not in self.used:
            p = min(0.8, 0.28 + 0.1 * (L0 - 2))
        else:
            return 0.0
        if V0 >= 2:
            if vn is None or vn.word < 0 or vn.word in self.used:
                return 0.0
            p *= 1.3
        elif V0 == 1:
            p *= 0.8
        if r == 1:
            p *= 0.5
        if L0 == 2:
            p *= TWO_LETTER_CLUE_FACTOR  # fewer two-letter answers
        if V0 == 2:
            p *= TWO_LETTER_CLUE_FACTOR
        if self.topic and L0 >= 2 and hn is not None and hn.word >= 0 \
                and self.topic in self.trie.words[hn.word].topics:
            p *= 1.8  # end the word here if it is on topic
        density = self.n_clue / max(1, k)
        p *= math.exp((TARGET_CLUE_DENSITY - density) * 6.0)
        return min(p, 0.9)

    # -- moves ----------------------------------------------------------
    def _place_letter(self, i: int, t: int, hc: Optional[Node], L: int, M: int,
                      vc: Optional[Node], Lv: int, Mv: int):
        changes: List[Tuple[List, int, object]] = []
        added: List[int] = []
        self.g[i] = t
        self.hnode[i], self.hlen[i] = hc, L
        self.vnode[i], self.vlen[i] = vc, Lv
        if self.need_v[i]:
            changes.append((self.need_v, i, True))
            self.need_v[i] = False
        ok = True
        if L == M:
            ok = self._end_across(i, L, hc, changes, added)
        if ok and Lv == Mv:
            ok = self._end_down(i, Lv, vc, i, changes, added)
        if not ok:
            self._undo(changes, added)
            self.g[i] = EMPTY
            return None
        return (changes, added, False)

    def _place_clue(self, i: int, hn: Optional[Node], L0: int, vn: Optional[Node], V0: int):
        lay = self.lay
        changes: List[Tuple[List, int, object]] = []
        added: List[int] = []
        self.g[i] = CLUE
        self.hnode[i] = self.vnode[i] = None
        self.hlen[i] = self.vlen[i] = 0
        if self.needs_down[i]:
            changes.append((self.needs_down, i, True))
            self.needs_down[i] = False
        ok = self._end_across(i - 1, L0, hn, changes, added)
        if ok:
            ok = self._end_down(i - lay.W, V0, vn, i, changes, added)
        if ok and lay.hspace[i] == 1:  # no room for a word to the right
            if not self._can_down(i):
                ok = False
            else:
                changes.append((self.needs_down, i, False))
                self.needs_down[i] = True
        if not ok:
            self._undo(changes, added)
            self.g[i] = EMPTY
            return None
        self.n_clue += 1
        return (changes, added, True)

    def _unplace(self, i: int, info) -> None:
        changes, added, was_clue = info
        self._undo(changes, added)
        self.g[i] = EMPTY
        if was_clue:
            self.n_clue -= 1

    def _end_across(self, last: int, L: int, node: Optional[Node], changes, added) -> bool:
        lay, W = self.lay, self.lay.W
        if L >= 2:
            if not self._add_word(node, L, added):
                return False
        elif L == 1:
            x = last
            if self.g[x - W] < 0:  # not continued from above
                if lay.vspace[x] <= 1:
                    return False
                changes.append((self.need_v, x, self.need_v[x]))
                self.need_v[x] = True
        owner = last - L
        if L < 2 and lay.kind[owner] == FREE_K:
            if not self._can_down(owner):
                return False
            changes.append((self.needs_down, owner, self.needs_down[owner]))
            self.needs_down[owner] = True
        return True

    def _end_down(self, last: int, L: int, node: Optional[Node], current: int,
                  changes, added) -> bool:
        lay, W = self.lay, self.lay.W
        if L >= 2:
            if not self._add_word(node, L, added):
                return False
        elif L == 1 and last != current and self.need_v[last]:
            return False
        owner = last - L * W
        if L < 2 and lay.kind[owner] == FREE_K and self.needs_down[owner]:
            return False
        return True

    def _add_word(self, node: Optional[Node], L: int, added: List[int]) -> bool:
        if node is None or node.word < 0 or node.word in self.used:
            return False
        if L == 2:
            if self.n_two >= self.max_two:
                return False
            self.n_two += 1
        self.used.add(node.word)
        added.append(node.word)
        return True

    def _can_down(self, i: int) -> bool:
        below = i + self.lay.W
        return below < len(self.g) and self.lay.kind[below] == FREE_K and self.lay.vspace[below] >= 2

    def _undo(self, changes, added) -> None:
        for arr, idx, old in reversed(changes):
            arr[idx] = old
        for wid in added:
            self.used.discard(wid)
            if self.word_len[wid] == 2:
                self.n_two -= 1

    # -- result ---------------------------------------------------------
    def grid_tokens(self) -> List[List[str]]:
        lay = self.lay
        out = []
        for r in range(lay.H):
            row = []
            for c in range(lay.W):
                v = self.g[r * lay.W + c]
                row.append(ALPHABET[v] if v >= 0 else "*" if v == FIXED else "#")
            out.append(row)
        return out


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

    for r in range(H):
        for c in range(W):
            if grid[r][c] != "#":
                continue
            starts = 0
            for d, dr, dc in (("right", 0, 1), ("down", 1, 0)):
                cells = run(r + dr, c + dc, dr, dc)
                if len(cells) >= 2:
                    wid = lookup.get(tuple(tok[x] for x in cells))
                    if wid is None:
                        raise GenerationError(f"not a word at {r},{c} {d}: {''.join(cells)}")
                    out.append(Placement(wid, d, r, c, r + dr, c + dc, len(cells)))
                    starts += 1
            if starts == 0:
                final[r][c] = "."
    return out, final


# Per size: how many complete fills to compare, and the attempt ceiling.
# Counted in attempts, never in seconds, so a seed always gives the same grid.
SEARCH = {
    "small": {"fills": 3, "attempts": 80},
    "medium": {"fills": 2, "attempts": 120},
    "large": {"fills": 1, "attempts": 160},
}
NODE_BUDGET = 8000
# Hard bound on the share of 2-letter answers while searching; the spec's softer
# target is used to pick the best fill. Small grids fill easily at 0.30; medium at
# 0.20 took ~20 s per puzzle and 0.15 failed (measured 2026-11-30).
SEARCH_TWO_LETTER_BOUND: Dict[str, float] = {"small": 0.30, "medium": 0.45, "large": 0.45}


def _max_two(layout: "Layout", size: str) -> int:
    expected_words = max(8, int(len(layout.order) * 0.45))
    return max(3, int(expected_words * SEARCH_TWO_LETTER_BOUND[size]))


def max_two_letters(size: str, title_area: bool = True) -> int:
    """Most 2-letter answers a grid of this size may have."""
    W, H = SIZES[size]
    return _max_two(Layout(W, H, TITLE_AREA[size] if title_area else None), size)


def _score(share: float, two_share: float, filler_share: float, opts: Options) -> float:
    s = 2.0 * min(share, opts.min_topic_share + 0.1) if opts.topic else 0.0
    s -= 1.5 * max(0.0, two_share - opts.max_two_letter_share)
    s -= 0.5 * filler_share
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
    for attempt in range(1, plan["attempts"] + 1):
        f = Filler(layout, trie, rng, NODE_BUDGET, max_two, opts.topic)
        try:
            ok = f.run()
        except _Abort:
            ok = False
        total_nodes += f.nodes
        if not ok:
            continue
        compared += 1
        placements, grid = extract_placements(f.grid_tokens(), trie)
        n = len(placements)
        two = sum(1 for p in placements if p.length == 2)
        fillers = sum(1 for p in placements if trie.words[p.word_id].filler)
        on_topic = sum(1 for p in placements if opts.topic in trie.words[p.word_id].topics) if opts.topic else 0
        share, two_share, filler_share = on_topic / n, two / n, fillers / n
        result = Fill(W, H, grid, area, placements, attempt, total_nodes, share, two_share)
        result.stats = {
            "words": n,
            "fillerShare": round(filler_share, 3),
            "clueCells": sum(row.count("#") for row in grid),
            "blankCells": sum(row.count(".") for row in grid),
            "fillsCompared": compared,
            "meetsTopicTarget": (not opts.topic) or share >= opts.min_topic_share,
            "meetsTwoLetterTarget": two_share <= opts.max_two_letter_share,
        }
        score = _score(share, two_share, filler_share, opts)
        if score > best_score:
            best, best_score = result, score
        if result.stats["meetsTopicTarget"] and result.stats["meetsTwoLetterTarget"]:
            break
        if compared >= plan["fills"]:
            break
    if best is None:
        raise GenerationError(f"no fill found in {plan['attempts']} attempts")
    best.attempts, best.nodes = attempt, total_nodes
    best.stats["fillsCompared"] = compared
    return best
