"""(c1x-opussheetwords, RVT_TAG_ALONG_PLANONLY) horizontal framing tags run along the beam only in views that look along model z"""
import numpy as np
from rvtsheets import annot


class D:
    def __init__(self, up): self._up_view = np.asarray(up, float)


def test_plan_looks_along_z():
    assert annot._looks_along_z(D([0, 0, 1])) and annot._looks_along_z(D([0, 0, -1]))


def test_section_does_not():
    assert not annot._looks_along_z(D([0, 1, 0]))          # detail / section view: model up is paper up (2022 rst_basic S001 tag 1457016)
