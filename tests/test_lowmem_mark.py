"""Low-memory lifts open in Revit but held other family types than Revit's EditFamily (2026-12-02, 2023 rst_basic): they must be marked unvalidated."""
import importlib.machinery, importlib.util, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from rvtx import cli


def test_lowmem_mark_flags_entry():
    r = {'status': 'written', 'validation': 'Revit 2017-2023 files open'}
    cli._lowmem_mark(r)
    assert r['lowmem'] is True and r['validation'].startswith('unvalidated (low-memory lift)')
    assert 'NOT VALIDATED' in r['risk_note']
