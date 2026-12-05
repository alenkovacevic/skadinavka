import random

import pytest

from skandi.cells import CellError, display, to_cells, word_breaks
from skandi.generator import Options, SIZES, fill, max_two_letters
from skandi import pack as pk
from skandi import puzzle as pz
from skandi.pack import latest_pack_version, load_pack_version, word_weights
from skandi.puzzle import build_puzzle, decode_answers, encode_answers, puzzle_code
from skandi.validate import check_puzzle


@pytest.fixture(scope="module")
def pack():
    return load_pack_version(latest_pack_version("bs"))


def test_digraphs_are_one_cell():
    assert to_cells("Ljubljana") == ["LJ", "U", "B", "LJ", "A", "N", "A"]
    assert to_cells("džezva") == ["DŽ", "E", "Z", "V", "A"]
    assert to_cells("konj") == ["K", "O", "NJ"]


def test_non_digraph_boundaries():
    assert to_cells("nad|živjeti")[2:4] == ["D", "Ž"]
    assert to_cells("injekcija")[:3] == ["I", "N", "J"]
    assert display("nad|živjeti") == "NADŽIVJETI"


def test_two_word_answers_fill_like_one_word():
    """RADOVATI SE sits in the grid as RADOVATISE; the space only marks where the second word starts."""
    assert to_cells("radovati se") == to_cells("radovatise")
    assert display("radovati  se") == "RADOVATI SE"
    assert word_breaks("radovati se") == [8]
    assert word_breaks("na veresiju") == [2]
    assert word_breaks("ljubljana") == []
    assert word_breaks("nad|živjeti") == []  # a digraph marker is not a word break
    assert word_breaks("ljiljan se") == [5]  # counted in cells (LJ is one)


def test_clues_carry_word_breaks(pack):
    from dataclasses import replace
    two = replace(pack, words=[replace(w, breaks=(2,)) if len(w.cells) >= 4 else w for w in pack.words])
    p = build_puzzle(two, Options(size="small"), 3)
    for c in p["clues"]:
        assert c.get("breaks") == ([2] if c["length"] >= 4 else None)


def test_two_word_answer_clue_rules():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    from build_pack import clue_problems
    assert clue_problems("RADOVATI SE", "Osjećati veselje") == []
    assert any("root" in m for _, m in clue_problems("RADOVATI SE", "Imati radost"))


def test_rejects_foreign_letters():
    with pytest.raises(CellError):
        to_cells("pizza!")
    with pytest.raises(CellError):
        to_cells("wifi")


def test_answer_encoding_roundtrip():
    tokens = ["LJ", "", "A", "DŽ", ""]
    assert decode_answers(encode_answers(tokens, "abc123"), "abc123") == tokens


@pytest.mark.parametrize("size", sorted(SIZES))
@pytest.mark.parametrize("topic", [None, "bih-svijet"])
def test_puzzles_follow_grid_rules(pack, size, topic):
    for seed in (1, 2):
        p = build_puzzle(pack, Options(size=size, topic=topic), seed)
        assert check_puzzle(p, pack) == []
        assert (p["width"], p["height"]) == SIZES[size]


def test_same_seed_same_puzzle(pack):
    opts = Options(size="small", topic="kultura-sport", difficulty="easy")
    a = build_puzzle(pack, opts, 99)
    b = build_puzzle(pack, opts, 99)
    assert a["code"] == b["code"] == puzzle_code(pack.version, 99, opts)
    assert a["answers"] == b["answers"] and a["clues"] == b["clues"]


def test_solution_word_uses_letter_cells(pack):
    p = build_puzzle(pack, Options(size="medium", solution=True), 5)
    sol = p["solution"]
    assert sol and len(sol["cells"]) == sol["length"] >= 5
    q = build_puzzle(pack, Options(size="medium", solution=False), 5)
    assert q["solution"] is None


def test_fixed_multiword_solution(pack):
    from skandi.generator import GenerationError
    p = None
    for seed in range(1, 21):  # not every grid has the letters; events search for a seed
        try:
            p = build_puzzle(pack, Options(size="large"), seed, solution_text="Hack the future")
            break
        except GenerationError:
            continue
    assert p is not None
    sol = p["solution"]
    assert sol["words"] == [4, 3, 6] and sol["length"] == 13 == len(sol["cells"])
    assert check_puzzle(p, pack) == []
    W = p["width"]
    letters = decode_answers(p["answers"], p["code"])
    assert "".join(letters[r * W + c] for r, c in sol["cells"]) == "HACKTHEFUTURE"


def test_fixed_solution_needs_its_letters(pack):
    from skandi.generator import GenerationError
    with pytest.raises(GenerationError):
        build_puzzle(pack, Options(size="small"), 3, solution_text="ŽŽŽŽŽŽŽŽŽŽŽŽŽŽŽŽŽŽŽŽ")


def test_clues_respect_length_limit(pack):
    assert all(len(c) <= 40 for w in pack.words for c in w.clues)


def test_clue_matches_puzzle_difficulty(pack):
    by_id = {w.id: w for w in pack.words}
    checked = 0
    for difficulty in ("easy", "hard"):
        p = build_puzzle(pack, Options(size="large", difficulty=difficulty), 11)
        for c in p["clues"]:
            w = by_id[int(c["clueKey"].split(":")[0])]
            level = w.clues_by_level.get(difficulty)
            if level:
                assert c["text"] in level
                checked += 1
    assert checked > 0, "no lexicon word with per-difficulty clues landed in the test puzzles"


# --- topic-bound clues: a word bound to other topics never appears in this topic's puzzle

def _w(pack, answer):
    return next(w for w in pack.words if w.answer == answer)


def test_tagged_filler_is_bound(pack):
    fe = _w(pack, "FE")
    assert fe.filler and fe.topics == frozenset({"nauka-priroda"}) and fe.clue_topics == ("nauka-priroda",)


def test_restricted_word_kept_out_of_other_topics(pack):
    fe = _w(pack, "FE")
    assert word_weights(pack, "kultura-sport", "medium")[fe.id] == 0.0
    assert word_weights(pack, "nauka-priroda", "medium")[fe.id] > 0
    assert word_weights(pack, "kultura-sport", "medium")[_w(pack, "DO").id] > 0


def test_clue_follows_puzzle_topic(pack):
    kg = _w(pack, "KG")
    assert pk.usable(kg, "nauka-priroda") and pk.usable(kg, "bih-svijet") and not pk.usable(kg, "kultura-sport")
    rng = random.Random(0)
    assert all(pz._pick_clue(kg, "medium", rng, "nauka-priroda")[1] == "Kilogram, skraćeno" for _ in range(10))
    assert all(pz._pick_clue(kg, "medium", rng, "bih-svijet")[1] == "Registarska oznaka Kragujevca"
               for _ in range(10))


def test_general_puzzle_keeps_all_words(pack):
    wt = word_weights(pack, None, "medium")
    assert all(wt[w.id] > 0 for w in pack.words)


def test_topic_puzzle_has_no_offtopic_words(pack):
    by_id = {w.id: w for w in pack.words}
    for topic in ("nauka-priroda", "bih-svijet", "kultura-sport"):
        p = build_puzzle(pack, Options(size="small", topic=topic), 4)
        for c in p["clues"]:
            assert pk.usable(by_id[int(c["clueKey"].split(":")[0])], topic, pack.fills)


# --- the bank compares more fills than live generation

def test_fills_is_deterministic(pack):
    o = Options(size="small", topic="bih")
    a, b = build_puzzle(pack, o, 7, fills=4), build_puzzle(pack, o, 7, fills=4)
    assert a["answers"] == b["answers"] and a["cells"] == b["cells"]


def test_fills_caps_compared_grids(pack):
    f = fill(pack, Options(size="small", topic="muzika"), 3, fills=4)
    assert 1 <= f.stats["fillsCompared"] <= 4


# --- small grids get a tighter 2-letter cap

@pytest.mark.parametrize("topic", [None, "bih", "muzika"])
def test_small_grid_two_letter_cap(pack, topic):
    f = fill(pack, Options(size="small", topic=topic), 11)
    assert sum(p.length == 2 for p in f.placements) <= max_two_letters("small")
    assert max_two_letters("small") < max_two_letters("medium")


def test_leveled_word_with_a_bound_clue_keeps_its_levels(pack):
    w = next((w for w in pack.words if w.clues_by_level and any(ct is not None for ct in w.clue_topics)), None)
    if w is None:
        pytest.skip("no leveled word with a topic-bound clue in this pack")
    bound = next(ct for ct in w.clue_topics if ct is not None)
    other = next(t.slug for t in pack.topics if t.slug != bound)
    rng = random.Random(1)
    for topic in (None, other):
        for _ in range(20):
            assert pz._pick_clue(w, "hard", rng, topic)[1] in w.clues_by_level["hard"]


# --- adaptive word-level generator (spec 2026-12-03)

def test_fill_reports_splits_and_density(pack):
    f = fill(pack, Options(size="medium"), 4)
    assert "splits" in f.stats
    assert 0 < f.stats["innerClueShare"] < 0.25


def test_special_edition_pack_still_builds(pack):
    """The real event pack (letter boosts, event words) still gives valid grids."""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    from special_edition import event_pack, load_event, options
    ev = load_event(Path(__file__).resolve().parents[2] / "data" / "events" / "htf2026.json")
    special = event_pack(pack, ev)
    for seed in (1, 2):
        p = build_puzzle(special, options(ev), seed)
        assert check_puzzle(p, special) == []
