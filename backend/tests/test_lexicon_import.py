import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from import_lexicon import base_pos, ekavian_twins, fold  # noqa: E402


def test_base_forms_by_tag():
    assert base_pos("rijeka", "rijeka", "Ncfsn") == "noun"
    assert base_pos("rijeke", "rijeka", "Ncfsg") is None          # inflected form
    assert base_pos("rijeka", "rijeka", "Ncfpg") is None          # same spelling, genitive plural
    assert base_pos("pjevati", "pjevati", "Vmn") == "verb"
    assert base_pos("lijep", "lijep", "Agpmsnn") == "adj"
    assert base_pos("lijepa", "lijep", "Agpfsnn") is None
    assert base_pos("brzo", "brzo", "Rgp") == "adv"
    assert base_pos("Mostar", "Mostar", "Npmsn") == "propn"


def test_ekavian_twin_is_detected():
    kept = {"rijeka", "htjeti", "lijep"}
    assert ekavian_twins("reka", kept) == "rijeka"
    assert ekavian_twins("hteti", kept) == "htjeti"
    assert ekavian_twins("lep", kept) == "lijep"
    assert ekavian_twins("rijeka", kept) is None


def test_fold_matches_diacritic_and_ije_misspellings():
    assert fold("dzamija") == fold("džamija")
    assert fold("uvjek") == fold("uvijek")
    assert fold("dodje") == fold("dođe")
    assert fold("kahva") != fold("kafa")
