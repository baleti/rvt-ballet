"""c4x-rvtgap 2026-12-06: a write-lab rvtw without last_shape_ok must make the gate raise, never fall back to the coarse rule that accepts CorruptModel sizes."""
import sys, types, pytest
import os; sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab'))
from savegate import adapters

def test_missing_last_shape_ok_raises(monkeypatch):
    real = adapters._ecc_last_shape_ok
    import rvtw
    monkeypatch.delattr(rvtw, 'last_shape_ok')
    with pytest.raises(RuntimeError):
        real(5030)

def test_present_rule_still_refuses_5030():
    assert not adapters._ecc_last_shape_ok(5030)

def test_gate_save_refuses_and_keeps_original(monkeypatch, tmp_path):
    import os, shutil, savegate as sg, rvtw
    S = os.path.expanduser('~/rvt-research/samples-rfa/racbasicsamplefamily-2024.rfa')
    if not os.path.exists(S): pytest.skip('sample absent')
    cur = tmp_path / 'f.rfa'; shutil.copy(S, cur); before = cur.read_bytes()
    monkeypatch.delattr(rvtw, 'last_shape_ok')
    doc = sg.open_doc(str(cur), None, sg.Config(allow_overwrite=True, require_gate=False, backup_keep=1))
    nb = bytearray(before); nb[-3000] ^= 1
    with pytest.raises(Exception):
        sg.save(doc, bytes(nb), {'modified': ['el:7']})
    assert cur.read_bytes() == before
