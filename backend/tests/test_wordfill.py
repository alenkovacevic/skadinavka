import random

import pytest

from skandi import wordfill
from skandi.generator import SIZES, TITLE_AREA, Layout
from skandi.pack import latest_pack_version, load_pack_version
from skandi.wordfill import slots_of, start_layout, word_index


@pytest.fixture(scope="module")
def pack():
    return load_pack_version(latest_pack_version("bs"))


def cell(lay, r, c):
    return r * lay.W + c


# --- layout rules

def test_open_layout_has_one_slot_per_row_and_column():
    lay = Layout(5, 5, None)
    slots = slots_of(lay, frozenset())
    assert len(slots) == 8 and all(len(s) == 4 for s in slots)


def test_letter_in_no_word_is_rejected():
    lay = Layout(5, 5, None)
    assert slots_of(lay, frozenset({cell(lay, 1, 2), cell(lay, 2, 1)})) is None


def test_clue_cell_must_start_a_word():
    lay = Layout(5, 5, None)
    assert slots_of(lay, frozenset({cell(lay, 4, 4)})) is None


def test_long_run_rejected():
    assert slots_of(Layout(5, 5, None), frozenset(), max_run=3) is None


def test_start_layout_is_valid_and_deterministic():
    lay = Layout(*SIZES["medium"], TITLE_AREA["medium"])
    a = start_layout(lay, random.Random(5))
    b = start_layout(lay, random.Random(5))
    assert a == b
    clue, slots = a
    assert slots_of(lay, clue) == slots
    assert len(clue) == round(0.08 * len(lay.order))



@pytest.mark.parametrize("size", sorted(SIZES))
def test_start_layout_works_for_every_size(size):
    lay = Layout(*SIZES[size], TITLE_AREA[size])
    for seed in range(5):
        clue, slots = start_layout(lay, random.Random(seed))
        assert slots_of(lay, clue) == slots
        assert max(len(s) for s in slots) <= wordfill.MAX_RUN


# --- word index

def test_word_index_bitsets(pack):
    idx = word_index(pack, None, "medium")
    for L, ids in idx.by_len.items():
        assert idx.full[L] == (1 << len(ids)) - 1
        first = idx.tokens[ids[0]]
        for p, tok in enumerate(first):
            assert idx.match[(L, p, tok)] & 1


# --- word-level search

from skandi.cells import TOKEN_ID, to_cells  # noqa: E402
from skandi.pack import Pack, Word  # noqa: E402
from skandi.wordfill import fill_slots  # noqa: E402


def tiny_pack(version, answers):
    words = []
    for i, a in enumerate(answers):
        cells = tuple(to_cells(a))
        words.append(Word(id=i, answer=a, cells=cells, tokens=tuple(TOKEN_ID[c] for c in cells),
                          topics=frozenset(), band=1, clues=("x", "y"), filler=False))
    return Pack(version, "bs", [], words)


def letters(lay, slots, words, idx):
    at = {}
    for s, wid in zip(slots, words):
        for i, tok in zip(s, idx.tokens[wid]):
            at.setdefault(i, set()).add(tok)
    return at


def test_fills_a_word_square():
    lay = Layout(4, 4, None)
    idx = word_index(tiny_pack("sq-1", ["KOS", "ALE", "PAS", "KAP", "OLA", "SES"]), None, "medium")
    slots = slots_of(lay, frozenset())
    r = fill_slots(slots, idx, random.Random(1))
    assert r.ok
    assert len(set(r.words)) == 6
    assert all(len(t) == 1 for t in letters(lay, slots, r.words, idx).values())


def test_reports_wipe_when_impossible():
    lay = Layout(4, 4, None)
    idx = word_index(tiny_pack("sq-2", ["KOS", "ALE", "PAS"]), None, "medium")
    r = fill_slots(slots_of(lay, frozenset()), idx, random.Random(1))
    assert r.ok is False
    assert sum(r.wipe) > 0


def test_same_rng_same_fill(pack):
    lay = Layout(*SIZES["medium"], TITLE_AREA["medium"])
    _, slots = start_layout(lay, random.Random(1))
    idx = word_index(pack, None, "medium")
    a = fill_slots(slots, idx, random.Random(3))
    b = fill_slots(slots, idx, random.Random(3))
    assert (a.ok, a.words, a.wipe) == (b.ok, b.words, b.wipe)


def test_two_letter_cap_holds():
    lay = Layout(3, 3, None)
    idx = word_index(tiny_pack("two-1", ["AB", "CD", "AC", "BD"]), None, "medium")
    slots = slots_of(lay, frozenset())
    assert fill_slots(slots, idx, random.Random(1)).ok
    assert fill_slots(slots, idx, random.Random(1), max_two=1).ok is False


# --- splitting and the adaptive loop

from skandi.generator import extract_placements  # noqa: E402
from skandi.pack import trie_for  # noqa: E402
from skandi.wordfill import adaptive_fill, grid_tokens, split  # noqa: E402


def test_split_keeps_layout_rules(pack):
    lay = Layout(*SIZES["medium"], TITLE_AREA["medium"])
    clue, slots = start_layout(lay, random.Random(2))
    longest = max(range(len(slots)), key=lambda k: len(slots[k]))
    wipe = [5 if k == longest else 0 for k in range(len(slots))]
    new_clue, new_slots = split(lay, clue, slots, wipe, word_index(pack, None, "medium"),
                                random.Random(1), max_two=99)
    assert len(new_clue) == len(clue) + 1 and clue < new_clue
    assert slots_of(lay, new_clue) == new_slots


def test_adaptive_fill_recovers_from_impossible_layout(pack, monkeypatch):
    short = Pack("short-1", "bs", [], [w for w in pack.words if len(w.tokens) <= 3])
    monkeypatch.setattr(wordfill, "START_DENSITY", 0.0)
    idx = word_index(short, None, "medium")
    results = (adaptive_fill(Layout(5, 5, None), idx, random.Random(seed), max_two=99) for seed in range(5))
    res = next((r for r in results if r is not None), None)
    assert res is not None  # one start may run out of splits; fill() then draws another
    assert res.splits >= 1
    assert all(len(s) <= 3 for s in res.slots)


def test_splits_respect_two_letter_cap(pack):
    lay = Layout(*SIZES["small"], None)
    idx = word_index(pack, None, "medium")
    results = [adaptive_fill(lay, idx, random.Random(seed), max_two=2) for seed in range(5)]
    filled = [r for r in results if r is not None]
    assert filled  # one start layout may fail; fill() then draws another
    assert all(sum(len(s) == 2 for s in r.slots) <= 2 for r in filled)


def test_adaptive_grid_follows_rules(pack):
    lay = Layout(*SIZES["medium"], TITLE_AREA["medium"])
    idx = word_index(pack, None, "medium")
    res = adaptive_fill(lay, idx, random.Random(6), max_two=99)
    assert res is not None
    grid = grid_tokens(lay, res.clue, res.slots, res.words, idx)
    placements, _ = extract_placements(grid, trie_for(pack, None, "medium"))
    assert len({p.word_id for p in placements}) == len(placements) == len(res.slots)
    covered = set()
    for p in placements:
        dr, dc = (0, 1) if p.dir == "right" else (1, 0)
        covered |= {(p.row + dr * k, p.col + dc * k) for k in range(p.length)}
    letters = {(r, c) for r, row in enumerate(grid) for c, v in enumerate(row) if v not in ("#", "*", ".")}
    assert letters == covered


# --- letters a fixed solution needs (special editions)

def test_needed_letters_are_tried_first():
    lay = Layout(4, 2, None)            # one across slot of 3 letters
    idx = word_index(tiny_pack("need-1", ["KOS", "FES", "RAK", "LAV"]), None, "medium")
    slots = slots_of(lay, frozenset())
    from skandi.cells import TOKEN_ID as T
    plain = {fill_slots(slots, idx, random.Random(s)).words[0] for s in range(10)}
    assert len(plain) > 1                # without a need, the choice varies
    for s in range(10):
        r = fill_slots(slots, idx, random.Random(s), need={T["F"]: 1})
        assert idx.tokens[r.words[0]] == tuple(T[c] for c in "FES")


# --- one-letter answers (spec 2026-12-02 part 1)

def test_lone_letter_after_a_clue_cell_becomes_an_answer():
    lay = Layout(5, 5, None)
    clue = frozenset({cell(lay, 4, 3)})          # starts no word of 2+ letters
    assert slots_of(lay, clue) is None           # not without one-letter answers
    slots = slots_of(lay, clue, max_one=1)
    assert (cell(lay, 4, 4),) in slots


def test_letter_in_no_word_is_clued_from_the_frame():
    lay = Layout(5, 5, None)
    clue = frozenset({cell(lay, 1, 2), cell(lay, 2, 1)})
    slots = slots_of(lay, clue, max_one=1)
    assert (cell(lay, 1, 1),) in slots


def test_one_letter_cap_holds():
    lay = Layout(5, 5, None)
    clue = frozenset({cell(lay, 1, 2), cell(lay, 2, 1), cell(lay, 4, 3)})   # needs two
    assert slots_of(lay, clue, max_one=1) is None
    assert slots_of(lay, clue, max_one=2) is not None


def test_one_letter_answer_fills_and_reads_back():
    lay = Layout(3, 3, None)
    clue = frozenset({cell(lay, 2, 1)})
    slots = slots_of(lay, clue, max_one=1)
    pack = tiny_pack("one-1", ["NO", "OS", "S"])
    idx = word_index(pack, None, "medium")
    r = fill_slots(slots, idx, random.Random(1))
    assert r.ok
    grid = grid_tokens(lay, clue, slots, r.words, idx)
    placements, final = extract_placements(grid, trie_for(pack, None, "medium"))
    single = [p for p in placements if p.length == 1]
    assert len(placements) == 3 and len(single) == 1
    p = single[0]
    assert (p.dir, p.clue_row, p.clue_col, p.row, p.col) == ("right", 2, 1, 2, 2)
    assert final[2][1] == "#"
