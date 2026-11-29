import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest

pytest.importorskip("odc.stac", reason="geo stack not installed")
from src.acquisition.multiscene_detect import acquisition_key, dedupe_by_acquisition


def _it(i):
    return SimpleNamespace(id=i)


def test_same_acquisition_two_baselines_keeps_newest():
    old = _it("S2B_MSIL2A_20220328T080609_R078_T37RDP_20220328T213136")
    new = _it("S2B_MSIL2A_20220328T080609_R078_T37RDP_20240522T074409")
    other = _it("S2A_MSIL2A_20220313T080731_R078_T37RDP_20240525T191816")
    out = dedupe_by_acquisition([old, new, other])
    assert len(out) == 3 - 1
    assert new in out and old not in out and other in out


def test_acquisition_key_drops_processing_time():
    a = acquisition_key("S2B_MSIL2A_20220328T080609_R078_T37RDP_20220328T213136")
    b = acquisition_key("S2B_MSIL2A_20220328T080609_R078_T37RDP_20240522T074409")
    assert a == b
