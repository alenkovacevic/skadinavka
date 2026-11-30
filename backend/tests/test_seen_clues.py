"""Serve-time clue swap: a clue the player already saw elsewhere is replaced by
another clue of the same answer that fits the puzzle's topic."""
import copy

import pytest

from skandi.generator import Options
from skandi.pack import latest_pack_version, load_pack_version, usable
from skandi.puzzle import build_puzzle, swap_seen_clues


@pytest.fixture(scope="module")
def pack():
    return load_pack_version(latest_pack_version("bs"))


@pytest.fixture(scope="module")
def puzzle(pack):
    return build_puzzle(pack, Options(size="medium", topic="bih"), 21)


def _words(pack):
    return {w.id: w for w in pack.words}


def _options(word, topic):
    cts = word.clue_topics or (None,) * len(word.clues)
    return [i for i, ct in enumerate(cts) if ct is None or ct == topic]


def test_seen_clue_is_swapped_for_another_of_the_same_answer(pack, puzzle):
    words = _words(pack)
    c = next(c for c in puzzle["clues"] if len(_options(words[int(c["clueKey"].split(":")[0])], "bih")) >= 2)
    out = swap_seen_clues(copy.deepcopy(puzzle), pack, {c["clueKey"]})
    new = next(x for x in out["clues"] if x["id"] == c["id"])
    wid, idx = map(int, new["clueKey"].split(":"))
    assert new["clueKey"] != c["clueKey"] and new["text"] != c["text"]
    assert wid == int(c["clueKey"].split(":")[0]) and words[wid].clues[idx] == new["text"]
    assert idx in _options(words[wid], "bih")
    others = [x for x in out["clues"] if x["id"] != c["id"]]
    assert others == [x for x in puzzle["clues"] if x["id"] != c["id"]]


def test_swap_is_stable_across_reloads(pack, puzzle):
    seen = {c["clueKey"] for c in puzzle["clues"]}
    a = swap_seen_clues(copy.deepcopy(puzzle), pack, seen)
    b = swap_seen_clues(copy.deepcopy(puzzle), pack, seen)
    assert a["clues"] == b["clues"]


def test_clue_without_an_alternative_stays(pack, puzzle):
    words = _words(pack)
    single = [c for c in puzzle["clues"] if len(_options(words[int(c["clueKey"].split(":")[0])], "bih")) == 1]
    if not single:
        pytest.skip("every clue in this puzzle has an alternative")
    out = swap_seen_clues(copy.deepcopy(puzzle), pack, {single[0]["clueKey"]})
    assert next(x for x in out["clues"] if x["id"] == single[0]["id"]) == single[0]


def test_other_pack_version_is_left_alone(pack, puzzle):
    old = dict(copy.deepcopy(puzzle), pack="bs-0")
    assert swap_seen_clues(copy.deepcopy(old), pack, {c["clueKey"] for c in puzzle["clues"]}) == old


@pytest.mark.parametrize("answer", ["AS", "NA", "KA", "PA", "ANA", "KO", "SA", "ON", "AKO", "ARA", "PI", "DA"])
def test_frequent_short_answers_have_several_general_clues(pack, answer):
    w = next(w for w in pack.words if w.answer == answer)
    cts = w.clue_topics or (None,) * len(w.clues)
    assert sum(1 for ct in cts if ct is None) >= 3
