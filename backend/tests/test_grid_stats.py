import sys
from pathlib import Path

import pytest

from skandi.pack import latest_pack_version, load_pack_version

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from grid_stats import measure  # noqa: E402

KEYS = {"inner_clue_share", "avg_len", "two_three_share", "seven_plus_share", "topic_share",
        "two_letter", "filler_share", "splits", "filled", "failed", "mean_s", "p90_s"}


@pytest.fixture(scope="module")
def pack():
    return load_pack_version(latest_pack_version("bs"))


def test_measure_reports_every_number(pack):
    m = measure(pack, "small", 2)
    assert set(m) == KEYS
    assert m["filled"] + m["failed"] == 2
    assert 0 < m["inner_clue_share"] < 1
    assert m["avg_len"] >= 2
    assert 0 <= m["seven_plus_share"] <= 1
