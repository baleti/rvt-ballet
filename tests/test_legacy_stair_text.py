"""Sketch stairs: Up / Down texts at the bottom / top riser (Revit 2022 PDF rme_basic sheet 584026, view 434394)."""
import glob, os
import numpy as np
import pytest

RME = (glob.glob(os.path.expanduser('~/rvt-research/corpus/2022/*rme_basic*.rvt')) or [''])[0]
# centre of Revit's words, paper feet (S584026.pdf)
REVIT = {'AB': [(1.229, 1.485), (1.229, 1.386), (2.974, .913), (1.183, .913), (1.974, 2.382)], 'AUF': [(1.229, 1.748), (1.229, 1.123), (2.023, 2.382)]}


@pytest.mark.skipif(not os.path.exists(RME), reason='public sample not present')
def test_rme_level2_stair_texts(monkeypatch):
    from rvtsheets.decode import Decoder
    from rvtsheets.viewdraw import ViewDrawer
    dec = Decoder(RME); doc = dec.doc()

    def texts():
        return [p for p in ViewDrawer(dec, doc).draw(434394)['prims'] if p['t'] == 'text' and p.get('text') in REVIT]
    tx = texts()
    assert sorted(p['text'] for p in tx) == ['AB'] * 5 + ['AUF'] * 3
    off = []
    for t, W in REVIT.items():
        ours = [np.asarray(p['origin'][:2], float) / 100 for p in tx if p['text'] == t]
        for w in W:      # only a common page offset is free
            off.append(min((np.array(w) - o for o in ours), key=lambda d: float(np.hypot(*(d - np.array([1.2586, 1.1901]))))))
    assert np.ptp(np.array(off), axis=0).max() < 0.0015      # paper ft (0.46 mm)
    monkeypatch.setenv('RVT_LEGACY_STAIR_TEXT', '0')
    assert texts() == []
