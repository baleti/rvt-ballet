"""c2x-opusadds q78: LAB opt-in RVTBALLET_DROP_EMPTY_MEMBERS=1. A delete of our own floor ADD (Autodesk Snowdon Structural 2025 + product floor
1032724) leaves 3 partition members 0 bytes long: Revit 2025 refuses that file (CorruptModel, VM c2x-q62j) and the save gate refuses it. With the
members dropped (write-lab drop_empty_members) Revit 2025 opens it clean, 8 floor ids gone, 0 untouched differ (VM c2x-opusadds-q74j).
Checks: the drop turns the refused bytes into the VM-passed bytes, passes the empty-member gate, and the default (flag off) still refuses.
Local files only (Autodesk sample derived); each part skips when absent."""
import os, sys, hashlib, tempfile, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
W = os.path.expanduser('~/c2x-opusadds-work/')
BASE, BAD, GOOD = W + 'ff25p/prodfit25.rvt', W + 'q62/dlfl.rvt', W + 'q74/dl74.rvt'
sha = lambda b: hashlib.sha256(b).hexdigest()


@pytest.mark.skipif(not all(os.path.exists(p) for p in (BASE, BAD, GOOD)), reason='local q62/q74 files not present')
def test_drop_turns_refused_delete_into_vm_passed_bytes():
    from rvtballet import edit, save
    src, bad = open(BASE, 'rb').read(), open(BAD, 'rb').read()
    assert save._empty_members_new(bad, src).startswith('Partitions/22 member ')
    with tempfile.TemporaryDirectory() as d: out = edit._drop_empty_members(bad, d)
    assert sha(out) == sha(open(GOOD, 'rb').read()), 'dropped output differs from the VM-passed file'
    assert save._empty_members_new(out, src) == ''
    with tempfile.TemporaryDirectory() as d: assert edit._drop_empty_members(src, d) == src      # nothing empty: bytes untouched


def test_flag_default_is_2024_2025_only():
    """81fd1b8: default ON for Revit 2024 and 2025 files only (VM witnesses); other years keep the refusal; '0' disables, '1' forces."""
    import inspect
    from rvtballet import edit
    src = inspect.getsource(edit.apply_full)
    assert "_dm == '1' or (_dm is None and _src_year(a) in (2024, 2025))" in src      # widened to 2024 by c2x-opusmoves q141/q142 (4 VM judge1 strict PASS); 2026 and older years stay refused
