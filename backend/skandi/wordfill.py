"""Adaptive word-level filler (spec docs/superpowers/specs/2026-12-03-adaptive-generator-design.md).

The layout comes first: a sparse set of clue cells inside the frame. Whole words then
go into the slots (runs of 2+ letter cells), hardest slot first. When a slot runs out
of words, a clue cell is added inside it and the fill starts again.

Everything random comes from the caller's `random.Random`; budgets count nodes, so a
seed always gives the same grid.
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Dict, FrozenSet, List, Optional, Tuple

from .cells import ALPHABET
from .generator import FIXED_K, FRAME_K, FREE_K, GenerationError, Layout
from .pack import Pack, word_weights
from .singles import single_answers

Slot = Tuple[int, ...]

START_DENSITY = 0.08   # share of the inner cells that start as clue cells
MAX_RUN = 11           # longest slot a layout may have
START_TRIES = 200      # redraws of the start layout before giving up


def slots_of(lay: Layout, clue: FrozenSet[int], max_run: int = MAX_RUN,
             max_one: int = 0) -> Optional[List[Slot]]:
    """The slots of a layout, across first then down, in grid order, then the
    one-letter slots (at most `max_one`; see skandi/singles.py).

    `clue` holds inner (free) cells; frame cells count as clue cells. None when a run
    is longer than `max_run`, a letter cell is in no slot, or a clue cell in `clue`
    starts no slot."""
    W, H = lay.W, lay.H
    kind = lay.kind

    def letter(i: int) -> bool:
        return kind[i] == FREE_K and i not in clue

    across: List[Slot] = []
    down: List[Slot] = []
    for lines, out in (([[r * W + c for c in range(W)] for r in range(H)], across),
                       ([[r * W + c for r in range(H)] for c in range(W)], down)):
        for line in lines:
            run: List[int] = []
            for i in line + [-1]:
                if i >= 0 and letter(i):
                    run.append(i)
                    continue
                if len(run) > max_run:
                    return None
                if len(run) >= 2:
                    out.append(tuple(run))
                run = []
    if max_one > 0:   # one-letter answers where the grid needs them (skandi/singles.py)
        singles = single_answers(W, H, letter, lambda i: kind[i] == FRAME_K or i in clue,
                                 clue.__contains__, across + down)
        if singles is None or len(singles) > max_one:
            return None
        return across + down + [(x,) for _, _, x in singles]
    covered = {i for s in across for i in s} | {i for s in down for i in s}
    if any(letter(i) and i not in covered for i in lay.order):
        return None
    starts_across = {s[0] for s in across}
    starts_down = {s[0] for s in down}
    for i in clue:
        if (i + 1) not in starts_across and (i + W) not in starts_down:
            return None
    return across + down


def start_layout(lay: Layout, rng: random.Random, density: float = START_DENSITY,
                 max_run: int = MAX_RUN, max_one: int = 0) -> Tuple[FrozenSet[int], List[Slot]]:
    """A sparse, valid layout: clue cells spread over rows and columns."""
    W = lay.W
    k = round(density * len(lay.order))
    for _ in range(START_TRIES):
        clue: set = set()
        rows: Dict[int, int] = {}
        cols: Dict[int, int] = {}
        while len(clue) < k:
            cands = [i for i in lay.order if i not in clue]
            rng.shuffle(cands)
            cands.sort(key=lambda i: rows.get(i // W, 0) + cols.get(i % W, 0))
            i = cands[rng.randrange(min(8, len(cands)))]
            clue.add(i)
            rows[i // W] = rows.get(i // W, 0) + 1
            cols[i % W] = cols.get(i % W, 0) + 1
        # break runs that are still too long (wide grids): one clue cell inside each
        while True:
            long = _long_runs(lay, clue, max_run)
            if not long:
                break
            run = max(long, key=len)
            L = len(run)
            spots = [p for p in range(L) if p <= max_run and L - p - 1 <= max_run]
            clue.add(run[spots[rng.randrange(len(spots))]])
        frozen = frozenset(clue)
        slots = slots_of(lay, frozen, max_run, max_one)
        if slots is not None:
            return frozen, slots
    raise GenerationError(f"no valid start layout in {START_TRIES} tries")


def _long_runs(lay: Layout, clue: set, max_run: int) -> List[Slot]:
    """Runs of letter cells longer than max_run, across then down."""
    W, H = lay.W, lay.H
    out: List[Slot] = []
    for lines in ([[r * W + c for c in range(W)] for r in range(H)],
                  [[r * W + c for r in range(H)] for c in range(W)]):
        for line in lines:
            run: List[int] = []
            for i in line + [-1]:
                if i >= 0 and lay.kind[i] == FREE_K and i not in clue:
                    run.append(i)
                    continue
                if len(run) > max_run:
                    out.append(tuple(run))
                run = []
    return out


class WordIndex:
    """Bitsets over the words of each length: which words have token t at position p."""

    def __init__(self, by_len: Dict[int, List[int]], tokens: Dict[int, Tuple[int, ...]],
                 weight: Dict[int, float]) -> None:
        self.by_len = by_len
        self.tokens = tokens
        self.weight = weight
        self.full: Dict[int, int] = {L: (1 << len(ids)) - 1 for L, ids in by_len.items()}
        self.match: Dict[Tuple[int, int, int], int] = {}
        for L, ids in by_len.items():
            for k, wid in enumerate(ids):
                for p, tok in enumerate(tokens[wid]):
                    key = (L, p, tok)
                    self.match[key] = self.match.get(key, 0) | (1 << k)


_index_cache: Dict[Tuple[str, Optional[str], str], WordIndex] = {}


def word_index(pack: Pack, topic: Optional[str], difficulty: str) -> WordIndex:
    key = (pack.version, topic, difficulty)
    idx = _index_cache.get(key)
    if idx is None:
        weights = word_weights(pack, topic, difficulty)
        by_len: Dict[int, List[int]] = {}
        tokens: Dict[int, Tuple[int, ...]] = {}
        weight: Dict[int, float] = {}
        for w in pack.words:
            wt = weights.get(w.id, 0.0)
            if wt <= 0:
                continue
            by_len.setdefault(len(w.tokens), []).append(w.id)
            tokens[w.id] = w.tokens
            weight[w.id] = wt
        idx = WordIndex(by_len, tokens, weight)
        _index_cache[key] = idx
    return idx


# ------------------------------------------------------------------ search

FILL_BUDGET = 4000    # search nodes per fill_slots call
CANDIDATE_CAP = 60    # words tried per slot visit
SMALL_DOMAIN = 512    # below this many candidates, read them from the bitset directly


@dataclass
class SlotFill:
    ok: bool
    words: List[int]      # word id per slot (same order as the slots); empty unless ok
    wipe: List[int]       # per slot: how often its candidates were cut to none
    nodes: int


class _Budget(Exception):
    pass


def _popcount(x: int) -> int:
    return bin(x).count("1")


def fill_slots(slots: List[Slot], idx: WordIndex, rng: random.Random,
               budget: int = FILL_BUDGET, max_two: int = 10 ** 9,
               need: Optional[Dict[int, int]] = None) -> SlotFill:
    """Fill every slot with a distinct word: hardest slot first, crossings checked.

    `need` (token -> count): letters the grid must contain, e.g. a special edition's
    fixed solution. Words with a still-missing letter are tried first."""
    n = len(slots)
    lens = [len(s) for s in slots]
    wipe = [0] * n
    missing = [k for k, L in enumerate(lens) if L not in idx.by_len]
    if missing:  # no word of that length at all: those slots are the ones to split
        for k in missing:
            wipe[k] = 1
        return SlotFill(False, [], wipe, 0)
    # crossings: slot k position p meets slot o position q
    at: Dict[int, List[Tuple[int, int]]] = {}
    for k, s in enumerate(slots):
        for p, i in enumerate(s):
            at.setdefault(i, []).append((k, p))
    cross: List[List[Tuple[int, int, int]]] = [[] for _ in range(n)]
    for pair in at.values():
        if len(pair) == 2:
            (a, pa), (b, pb) = pair
            cross[a].append((pa, b, pb))
            cross[b].append((pb, a, pa))
    # candidate order per length, fixed for this call
    order: Dict[int, List[int]] = {}
    for L in sorted(set(lens)):
        ids = idx.by_len[L]
        keys = [rng.random() ** (1.0 / idx.weight[w]) for w in ids]
        order[L] = sorted(range(len(ids)), key=lambda k: -keys[k])
    rank: Dict[int, List[int]] = {}
    for L, o in order.items():
        r = [0] * len(o)
        for pos, j in enumerate(o):
            r[j] = pos
        rank[L] = r
    dom = [idx.full[L] for L in lens]
    cnt = [len(idx.by_len[L]) for L in lens]   # popcount of dom, kept up to date
    val: List[Optional[int]] = [None] * n
    used: set = set()
    two = [0]
    nodes = [0]
    cell_tok: Dict[int, int] = {}   # letters placed so far, by cell
    have: Dict[int, int] = {}       # token -> cells holding it

    def in_order(L: int, d: int, count: int):
        """The words in bitset d, in this call's candidate order."""
        if count <= SMALL_DOMAIN:   # few words: read the bits, sort by rank
            bits = []
            while d:
                low = d & -d
                bits.append(low.bit_length() - 1)
                d ^= low
            bits.sort(key=rank[L].__getitem__)
            return bits
        return (j for j in order[L] if (d >> j) & 1)

    def candidates(L: int, d: int, count: int):
        pref = 0
        if need:
            for t, c in need.items():
                if have.get(t, 0) < c:
                    for p in range(L):
                        pref |= idx.match.get((L, p, t), 0)
            pref &= d
        if pref:
            pc = _popcount(pref)
            yield from in_order(L, pref, pc)
            d &= ~pref
            count -= pc
        yield from in_order(L, d, count)

    def rec() -> bool:
        nodes[0] += 1
        if nodes[0] > budget:
            raise _Budget
        best, best_count = -1, 1 << 62
        for k in range(n):
            if val[k] is None and cnt[k] < best_count:
                best, best_count = k, cnt[k]
        if best < 0:
            return True
        k, L, d = best, lens[best], dom[best]
        if L == 2 and two[0] >= max_two:
            return False
        ids = idx.by_len[L]
        tried = 0
        for j in candidates(L, d, best_count):
            wid = ids[j]
            if wid in used:
                continue
            tried += 1
            if tried > CANDIDATE_CAP:
                break
            toks = idx.tokens[wid]
            saved: List[Tuple[int, int, int]] = []
            ok = True
            for p, o, q in cross[k]:
                if val[o] is not None:
                    continue
                nd = dom[o] & idx.match.get((lens[o], q, toks[p]), 0)
                saved.append((o, dom[o], cnt[o]))
                dom[o] = nd
                cnt[o] = _popcount(nd) if nd else 0
                if not nd:
                    wipe[o] += 1
                    ok = False
                    break
            if ok:
                val[k] = wid
                used.add(wid)
                two[0] += L == 2
                new_cells = []
                for i, t in zip(slots[k], toks):
                    if i not in cell_tok:
                        cell_tok[i] = t
                        have[t] = have.get(t, 0) + 1
                        new_cells.append(i)
                if rec():
                    return True
                for i in new_cells:
                    have[cell_tok[i]] -= 1
                    del cell_tok[i]
                val[k] = None
                used.discard(wid)
                two[0] -= L == 2
            for o, old, old_cnt in reversed(saved):
                dom[o], cnt[o] = old, old_cnt
        return False

    try:
        ok = rec()
    except _Budget:
        ok = False
    return SlotFill(ok, [w for w in val] if ok else [], wipe, nodes[0])


# ------------------------------------------------------------- splitting

MAX_SPLITS = 30       # clue cells added to one start layout before giving up on it
SPLIT_SLOTS = 4       # slots that ran dry most, considered for a split
SPLIT_LENGTH_BIAS = 0.0  # >0 favours splits that leave longer pieces


def split(lay: Layout, clue: FrozenSet[int], slots: List[Slot], wipe: List[int],
          idx: WordIndex, rng: random.Random,
          max_two: int, max_one: int = 0) -> Optional[Tuple[FrozenSet[int], List[Slot]]]:
    """Add one clue cell inside a slot that ran dry, where the new pieces have the
    most words of their lengths. None if no cell can take a clue."""
    worst = sorted(range(len(slots)), key=lambda k: (-wipe[k], k))[:SPLIT_SLOTS]
    old = set(slots)
    best: List[Tuple[int, FrozenSet[int], List[Slot]]] = []
    best_score = -1
    seen: set = set()
    for k in worst:
        for i in slots[k]:
            if i in seen:
                continue
            seen.add(i)
            new_clue = clue | {i}
            new_slots = slots_of(lay, new_clue, MAX_RUN, max_one)
            if new_slots is None or sum(len(s) == 2 for s in new_slots) > max_two:
                continue
            score = sum(_piece_value(len(s), idx) for s in new_slots if s not in old)
            if score > best_score:
                best, best_score = [(i, new_clue, new_slots)], score
            elif score == best_score:
                best.append((i, new_clue, new_slots))
    if not best:
        return None
    _, new_clue, new_slots = best[rng.randrange(len(best))]
    return new_clue, new_slots


def _piece_value(L: int, idx: WordIndex) -> float:
    """How good a slot of length L left by a split is: words of that length, with
    longer pieces favoured by SPLIT_LENGTH_BIAS."""
    return len(idx.by_len.get(L, ())) * L ** SPLIT_LENGTH_BIAS


@dataclass
class AdaptiveResult:
    clue: FrozenSet[int]
    slots: List[Slot]
    words: List[int]
    splits: int
    nodes: int


def adaptive_fill(lay: Layout, idx: WordIndex, rng: random.Random,
                  max_two: int, need: Optional[Dict[int, int]] = None,
                  max_one: int = 0) -> Optional[AdaptiveResult]:
    """Fill from a sparse start layout, adding a clue cell where the fill runs dry.
    `max_one`: one-letter answers allowed (0 when the pack has none).
    None when this start layout can't be filled within MAX_SPLITS splits."""
    clue, slots = start_layout(lay, rng, START_DENSITY, MAX_RUN, max_one)
    nodes = 0
    splits = 0
    while True:
        total = [0] * len(slots)
        for _ in range(2):
            r = fill_slots(slots, idx, rng, FILL_BUDGET, max_two, need)
            nodes += r.nodes
            if r.ok:
                return AdaptiveResult(clue, slots, r.words, splits, nodes)
            total = [a + b for a, b in zip(total, r.wipe)]
        if splits >= MAX_SPLITS:
            return None
        nxt = split(lay, clue, slots, total, idx, rng, max_two, max_one)
        if nxt is None:
            return None
        clue, slots = nxt
        splits += 1


def grid_tokens(lay: Layout, clue: FrozenSet[int], slots: List[Slot], words: List[int],
                idx: WordIndex) -> List[List[str]]:
    """The filled grid: letters, '#' for clue cells (frame included), '*' for the title area."""
    cells = ["#"] * (lay.W * lay.H)
    for i, k in enumerate(lay.kind):
        if k == FIXED_K:
            cells[i] = "*"
    for s, wid in zip(slots, words):
        for i, tok in zip(s, idx.tokens[wid]):
            cells[i] = ALPHABET[tok]
    return [cells[r * lay.W:(r + 1) * lay.W] for r in range(lay.H)]
