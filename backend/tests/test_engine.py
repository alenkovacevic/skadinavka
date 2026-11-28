import pytest

from skandi.cells import CellError, display, to_cells
from skandi.generator import Options, SIZES
from skandi.pack import latest_pack_version, load_pack_version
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


def test_rejects_foreign_letters():
    with pytest.raises(CellError):
        to_cells("pizza!")
    with pytest.raises(CellError):
        to_cells("wifi")


def test_answer_encoding_roundtrip():
    tokens = ["LJ", "", "A", "DŽ", ""]
    assert decode_answers(encode_answers(tokens, "abc123"), "abc123") == tokens


@pytest.mark.parametrize("size", sorted(SIZES))
@pytest.mark.parametrize("topic", [None, "geografija"])
def test_puzzles_follow_grid_rules(pack, size, topic):
    for seed in (1, 2):
        p = build_puzzle(pack, Options(size=size, topic=topic), seed)
        assert check_puzzle(p, pack) == []
        assert (p["width"], p["height"]) == SIZES[size]


def test_same_seed_same_puzzle(pack):
    opts = Options(size="small", topic="sport", difficulty="easy")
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
