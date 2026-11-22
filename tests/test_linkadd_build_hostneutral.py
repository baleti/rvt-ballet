"""Host-neutral helpers of the link-instance add (Autodesk Snowdon samples only; skipped when absent)."""
import os, sys, glob, struct, pytest
sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research', '~/src/rvt-extract/tools', '~/pubprep/rvt-ballet/tools')]
FILES = sorted(glob.glob(os.path.expanduser('~/rvt-research/corpus/2024/4[2-7]_Snowdon*.rvt')))
pytest.importorskip('olefile'); rvtfmt = pytest.importorskip('rvtfmt'); LB = pytest.importorskip('rvt_linkadd_build')
import olefile
def g(f, s): return rvtfmt.inflate_stream(olefile.OleFileIO(f).openstream(s).read())[1]
@pytest.mark.skipif(not FILES, reason='no samples')
def test_counter_pair_bump_is_exactly_one_pair_or_refused():
    ok = 0
    for f in FILES:
        lt = g(f, 'Global/Latest')
        try: out = LB.bump_text_counters(lt)
        except ValueError: continue
        ok += 1
        assert len(out) - len(lt) in (0, 2 * 2)          # one digit more in both counters only when 9 -> 10 (+2 B each)
        assert LB._CTR.search(out)
    assert ok >= 1
@pytest.mark.skipif(not FILES, reason='no samples')
def test_inc_value_is_a_plausible_small_u32():
    for f in FILES:
        q = LB.derive_inc_value(g(f, 'Global/DocumentIncrementTable')); assert 0 < q < 10_000_000
import subprocess, tempfile
@pytest.mark.skipif(not os.environ.get('LINKADD_SRC') or not os.environ.get('LINKADD_INST'), reason='set LINKADD_SRC (a host .rvt with a link instance) and LINKADD_INST (its id); heavy, run alone')
def test_clone_leaves_contents_untouched_and_verifies():
    """Regression: the clone with a rewritten Contents stream failed to open in Revit 2024 (CArchiveException 105); the default must keep Contents byte-equal and the exact verifier must accept it."""
    src = os.environ['LINKADD_SRC']; tools = os.path.expanduser('~/src/rvt-extract/tools'); d = tempfile.mkdtemp(); out = d + '/o.rvt'
    r = subprocess.run([sys.executable, tools + '/rvt_linkadd_clone.py', src, out, '--inst', os.environ['LINKADD_INST']], capture_output=True, text=True); assert r.returncode == 0, r.stderr
    assert olefile.OleFileIO(src).openstream('Contents').read() == olefile.OleFileIO(out).openstream('Contents').read()
    v = subprocess.run([sys.executable, tools + '/rvt_linkadd_verify.py', src, out], capture_output=True, text=True); assert 'VERIFY OK' in v.stdout, v.stdout + v.stderr
    os.remove(out)
