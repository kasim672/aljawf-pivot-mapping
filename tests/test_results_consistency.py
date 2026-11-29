"""Consistency checks on saved results. Skipped when the result files are absent
(for example on a fresh CI checkout without regenerated outputs)."""
import json
import os

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PER_SCENE = os.path.join(ROOT, "results", "multiscene_per_scene.json")

pytestmark = pytest.mark.skipif(not os.path.exists(PER_SCENE),
                                reason="results/multiscene_per_scene.json not present")


def _rows():
    return json.load(open(PER_SCENE))


def test_no_duplicate_acquisition_within_year():
    seen = set()
    for r in _rows():
        key = (r["year"], "_".join(r["scene_id"].split("_")[:5]))
        assert key not in seen, f"duplicate acquisition {key}"
        seen.add(key)


def test_accepted_scenes_meet_coverage_rule():
    for r in _rows():
        assert r["valid_fraction"] >= 0.95, r["scene_id"]
