"""c5x-opusupgrade 2026-11-30: vcheck.stream_checks flags a Partitions/Global stream whose last ECC page has a size Revit never writes
(N=5030 (11,65,619): Revit 2023 CorruptModel) and accepts Revit's choice for the same data (N=5047). Synthetic payload."""
import os, sys
sys.path[:0] = [os.path.join(os.path.dirname(__file__), '..', 'write-lab'), os.path.join(os.path.dirname(__file__), '..')]
import rvtw, ecc, vcheck

class _E:
    def __init__(s, d): s.data = d

def _stream(N):
    tail = bytes((i * 7) & 0xff for i in range(ecc.data_capacity(N)))
    return ecc.parity(tail, N)

def _errs(name, N):
    vcheck.errs.clear(); vcheck.warns.clear()
    try: vcheck.stream_checks({name: _E(_stream(N))})
    except Exception: pass      # later gzip checks fail on the synthetic payload; only the page checks matter here
    return [e for e in vcheck.errs if 'last page size' in e]

def test_non_revit_size_flagged():
    assert _errs('Partitions/48', 5030)
    assert _errs('Global/ElemTable', 5030)

def test_revit_size_accepted():
    assert not _errs('Partitions/48', 5047)
    assert not _errs('Partitions/48', 8654)
