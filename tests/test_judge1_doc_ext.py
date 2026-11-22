"""judge1 opens an edited output in the guest under the ORIGINAL's document extension (no VM needed).
Regression: template outputs named .rvt / .saved were refused by Revit with FileAccessException ('not a valid .rvt file, try .rte'),
which the judge recorded as FAIL although the same bytes PASS under .rte (7 ledger rows, 2026-11-18..21)."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
import rvt_judge1 as J

def test_doc_ext_follows_original():
    assert J.doc_ext('/w/out.rvt', '/c/Construction-DefaultMetric.rte') == '.rte'
    assert J.doc_ext('/w/c2025_out.saved', '/c/x.RTE') == '.rte'
    assert J.doc_ext('/w/a.rvt', '/c/b.rvt') == '.rvt'
    assert J.doc_ext('/w/fam_out.rvt', '/c/door.rfa') == '.rfa'
    assert J.doc_ext('/w/a.rte', '/c/orig.bin') == '.rte'      # unknown original kind: keep the output's own

def test_output_opens_use_doc_ext():
    code = open(J.__file__).read()      # both guest opens of the OUTPUT (judged open + element-dump open) pass the original's kind
    assert "'j1o%s' % osha[:8], wd, ext=doc_ext(c['out'], c['orig']))" in code
    assert "'j1y%s' % osha[:8], wd, ed=ids, ext=doc_ext(c['out'], c['orig']))" in code

def test_open_flake_classifier():
    serious = 'DIALOG TaskDialog_Serious_Error_Occurred\nRESULT fail phase=open OperationCanceledException: Opening was canceled.'
    assert J.open_flake(serious)
    assert not J.open_flake('RESULT fail phase=open CorruptModelException: The model could not be opened (CArchiveException 105)')
    assert not J.open_flake('RESULT ok')
    assert not J.open_flake('DIALOG TaskDialog_Serious_Error_Occurred\nRESULT fail phase=open ModificationForbiddenException: x')

def test_wrong_extension_maps_to_infra_in_source():
    code = open(J.__file__).read()
    assert "if code == 1 and 'Try changing the file' in why: code, why = 3," in code
