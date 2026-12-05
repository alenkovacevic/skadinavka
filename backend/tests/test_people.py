"""People per topic (data/bs/ljudi/*.txt): initials and names, checked against the person's name."""
import json
import sys
from pathlib import Path

import pytest

from skandi.cells import to_cells
from skandi.pack import latest_pack_version, load_pack_version

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from verify_people import full_name, initials, person_problems, read_lines  # noqa: E402


@pytest.fixture(scope="module")
def pack():
    return load_pack_version(latest_pack_version("bs"))


def test_initials_match_name():
    assert initials("Meša Selimović") == ["M", "S"]
    assert initials("Ljubomir Simović") == ["LJ", "S"]
    assert initials("Kemal Monteno") == ["K", "M"]
    assert initials("Džemal Bijedić") == ["DŽ", "B"]
    assert initials("Mak Dizdar (pjesnik)") == ["M", "D"]


def test_initials_line_rules():
    ok = "Meša Selimović"
    assert person_problems(["M", "S"], ok, "Meša Selimović") == []
    assert person_problems(["M", "X"], ok, "Meša Selimović")          # wrong letters
    assert person_problems(["M", "S"], "Inic. pisca Selimovića", "Meša Selimović")  # not the full name
    assert person_problems(["M", "S"], ok, "")                        # Wikipedia title required
    assert person_problems(["A", "D"], "Alexandre Dumas", "Alexandre Dumas (otac)") == []


def test_full_name_drops_the_disambiguation():
    assert full_name("Alexandre Dumas (otac)") == "Alexandre Dumas"
    assert full_name("Meša Selimović") == "Meša Selimović"


def test_name_line_rules():
    assert person_problems(to_cells("MEŠA"), "Ime pisca Selimovića", "Meša Selimović") == []
    assert person_problems(to_cells("TESLA"), "Prezime izumitelja Nikole", "Nikola Tesla") == []
    assert person_problems(to_cells("MEHO"), "Ime pisca Selimovića", "Meša Selimović")  # not in the name


def test_people_clues_are_bound(pack):
    """Every initials clue is the full name, bound to the theme of each category the
    person is listed in (data/bs/topics.json: a theme includes categories)."""
    meta = json.loads((Path(__file__).resolve().parents[2] / "data" / "bs" / "topics.json").read_text("utf-8"))
    theme_of = {c: th["slug"] for th in meta["topics"] for c in th["includes"]}
    by_cells = {tuple(w.cells): w for w in pack.words}
    for row in read_lines():
        cells = to_cells(row["answer"])
        if len(cells) != 2:
            continue
        w = by_cells[tuple(cells)]
        bound = set(zip(w.clues, w.clue_topics))
        assert (row["clue"], theme_of.get(row["topic"], row["topic"])) in bound, row["where"]


def test_person_in_two_topics_gets_the_topic_clue():
    from skandi.pack import Word
    from skandi.puzzle import _pick_clue
    import random
    w = Word(id=0, answer="CD", cells=("C", "D"), tokens=(), topics=frozenset({"nauka", "priroda"}), band=1,
             clues=("Charles Darwin", "Charles Darwin"), filler=False,
             clue_topics=("nauka", "priroda"))
    for topic, want in (("nauka", 0), ("priroda", 1)):
        for seed in range(5):
            assert _pick_clue(w, "medium", random.Random(seed), topic) == (want, "Charles Darwin")


def test_name_outside_alphabet_is_reported_not_raised():
    assert person_problems(["V", "M"], "Wolfgang Mozart", "Wolfgang Mozart")


def test_initials_need_only_the_first_letters():
    assert initials("Elvis Presley") == ["E", "P"]
    assert initials("Jimi Hendrix") == ["J", "H"]
    assert initials("Johann Strauss mlađi") == ["J", "S"]
    assert initials("Njegoš Petrović") == ["NJ", "P"]


def test_same_clue_unbound_and_bound_is_not_a_conflict():
    from build_pack import _add_clue
    e = {"clues": ["Ime pisca Selimovića"], "clue_topics": [None]}
    assert _add_clue(e, "Ime pisca Selimovića", "bih")          # already usable everywhere
    assert e["clue_topics"] == [None]
    b = {"clues": ["Charles Darwin"], "clue_topics": ["nauka"]}
    assert not _add_clue(b, "Charles Darwin", "priroda")  # two topics: a real conflict
    u = {"clues": ["Meša Selimović"], "clue_topics": ["bih"]}
    assert _add_clue(u, "Meša Selimović", None) and u["clue_topics"] == [None]


def test_batch_response_maps_back_to_titles():
    from verify_people import map_batch
    resp = {"query": {
        "normalized": [{"from": "Meša_Selimović", "to": "Meša Selimović"}],
        "redirects": [{"from": "Ivo Andric", "to": "Ivo Andrić"}],
        "pages": [{"title": "Meša Selimović", "extract": "Bosanskohercegovački pisac."},
                  {"title": "Ivo Andrić", "extract": "Pisac, nobelovac."},
                  {"title": "Nepostojeći Čovjek", "missing": True}]}}
    got = map_batch(resp, ["Meša_Selimović", "Ivo Andric", "Nepostojeći Čovjek"])
    assert got == {"Meša_Selimović": "Bosanskohercegovački pisac.",
                   "Ivo Andric": "Pisac, nobelovac.", "Nepostojeći Čovjek": None}


def test_fetch_retries_after_429(monkeypatch):
    import io
    import json
    import urllib.error
    import verify_people
    calls = []

    def fake_urlopen(req, timeout=0):
        calls.append(req.full_url)
        if len(calls) == 1:
            raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests", {"Retry-After": "0"}, None)
        return io.BytesIO(json.dumps({"query": {"pages": [{"title": "Nikola Tesla", "extract": "Izumitelj."}]}}).encode())

    monkeypatch.setattr(verify_people.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(verify_people.time, "sleep", lambda s: None)
    assert verify_people.fetch_batch("bs", ["Nikola Tesla"]) == {"Nikola Tesla": "Izumitelj."}
    assert len(calls) == 2
