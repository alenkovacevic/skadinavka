import sys
from pathlib import Path

import pytest

from skandi.pack import latest_pack_version, load_pack_version

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from topic_share import measure  # noqa: E402


@pytest.fixture(scope="module")
def pack():
    return load_pack_version(latest_pack_version("bs"))


def test_measure_reports_share_and_two_letter(pack):
    m = measure(pack, "nauka", "small", seeds=2)
    assert set(m) == {"share", "share_min", "two_letter", "offtopic", "seconds", "failed"}
    assert 0.0 <= m["share_min"] <= m["share"] <= 1.0
    assert m["failed"] == 0
