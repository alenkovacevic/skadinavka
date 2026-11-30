"""People per topic (data/bs/ljudi/*.txt): initials and names, checked against the person's name."""
import sys
from pathlib import Path

import pytest

from skandi.cells import to_cells
from skandi.pack import latest_pack_version, load_pack_version

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from verify_people import initials, person_problems  # noqa: E402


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
    ok = "Inic. pisca Selimovića"
    assert person_problems(["M", "S"], ok, "Meša Selimović") == []
    assert person_problems(["M", "X"], ok, "Meša Selimović")          # wrong letters
    assert person_problems(["M", "S"], "Pisac Selimović", "Meša Selimović")  # no "Inic." prefix
    assert person_problems(["M", "S"], ok, "")                        # Wikipedia title required


def test_name_line_rules():
    assert person_problems(to_cells("MEŠA"), "Ime pisca Selimovića", "Meša Selimović") == []
    assert person_problems(to_cells("TESLA"), "Prezime izumitelja Nikole", "Nikola Tesla") == []
    assert person_problems(to_cells("MEHO"), "Ime pisca Selimovića", "Meša Selimović")  # not in the name


def test_people_clues_are_bound(pack):
    for w in pack.words:
        for clue, topic in zip(w.clues, w.clue_topics or (None,) * len(w.clues)):
            if clue.startswith("Inic."):
                assert len(w.cells) == 2 and topic is not None, w.answer


def test_name_outside_alphabet_is_reported_not_raised():
    assert person_problems(["V", "M"], "Inic. kompozitora Mozarta", "Wolfgang Mozart")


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
    b = {"clues": ["Inic. prirodnjaka Darwina"], "clue_topics": ["nauka"]}
    assert not _add_clue(b, "Inic. prirodnjaka Darwina", "priroda")  # two topics: a real conflict
    u = {"clues": ["Inic. pisca Selimovića"], "clue_topics": ["bih"]}
    assert _add_clue(u, "Inic. pisca Selimovića", None) and u["clue_topics"] == [None]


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
