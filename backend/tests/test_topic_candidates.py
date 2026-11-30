"""Candidate pool of new short topic words (backend/tools/topic_candidates.py)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from topic_candidates import collect  # noqa: E402

LEX = {
    "ROK": {"pos": "noun", "cells": "3", "freq_rank": "900"},
    "MESTA": {"pos": "noun", "cells": "5", "freq_rank": "500"},
    "SOL": {"pos": "noun", "cells": "3", "freq_rank": "300"},
    "TITO": {"pos": "propn", "cells": "4", "freq_rank": "100"},
}


def test_skips_pack_and_excluded_words():
    c = collect({"UNA"}, {"MESTA"}, LEX, {"MESTA": ["geografija"], "ROK": ["muzika"]},
                {"bih": ["UNA", "BUŽIM"]})
    assert sorted(x.answer for x in c) == ["BUŽIM", "ROK"]


def test_merges_topics_across_sources():
    c = collect(set(), set(), LEX, {"SOL": ["hrana"]}, {"muzika": ["SOL"]})
    assert len(c) == 1 and c[0].topics == ("hrana", "muzika") and c[0].source == "qwen+list"


def test_respects_max_cells():
    c = collect(set(), set(), LEX, {}, {"bih": ["BUŽIM", "HERCEGOVINA"]}, max_cells=7)
    assert [x.answer for x in c] == ["BUŽIM"]


def test_qwen_proper_nouns_are_left_out():
    assert collect(set(), set(), LEX, {"TITO": ["bih"]}, {}) == []


def test_sorted_shortest_first_then_most_frequent():
    c = collect(set(), set(), LEX, {"ROK": ["muzika"], "SOL": ["muzika"]}, {"muzika": ["BAS", "OBOA"]})
    assert [x.answer for x in c] == ["SOL", "ROK", "BAS", "OBOA"]


def test_topic_tags_add_topics_to_existing_words():
    from build_pack import apply_topic_tags
    entries = {("S", "A", "R", "M", "A"): {"answer": "SARMA", "topics": {"bih"}}}
    errors = apply_topic_tags(entries, [("SARMA", "hrana"), ("NEPOSTOJI", "hrana"), ("SARMA", "xyz")],
                              {"bih", "hrana"})
    assert entries[("S", "A", "R", "M", "A")]["topics"] == {"bih", "hrana"}
    assert len(errors) == 2   # unknown word, unknown topic
