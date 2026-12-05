"""Low-memory lifts open in Revit but held other family types than Revit's EditFamily (2026-12-02, 2023 rst_basic): they must be marked unvalidated."""
import importlib.machinery, importlib.util, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from rvtx import cli


def test_lowmem_mark_flags_entry():
    r = {'status': 'written', 'validation': 'Revit 2017-2023 files open'}
    cli._lowmem_mark(r)
    assert r['lowmem'] is True and r['validation'].startswith('low-memory lift')
    assert 'LOW-MEMORY LIFT' in r['risk_note']


def test_lowmem_equals_normal_2023():
    """opt-in (RVTX_FRESH=1, about 5 minutes, needs RVT_RESEARCH with the low-memory extract, e.g. ~/rvt-research-h1b): the low-memory lift must equal the normal lift in all content streams. Failed 23/52 before the m_pParams fix."""
    import glob, hashlib, subprocess, tempfile, pytest
    olefile = pytest.importorskip('olefile')
    src = os.path.expanduser('~/rvtfix/corpus/2023/36_rst_basic_sample_project.rvt'); rr = os.environ.get('RVT_RESEARCH', '')
    if os.environ.get('RVTX_FRESH') != '1' or not os.path.exists(src) or not rr:
        pytest.skip('opt-in; needs the corpus and RVT_RESEARCH with low-memory support')
    VOL = ('BasicFileInfo', 'Global/History', 'PartAtom', 'Global/DocumentIncrementTable')
    def sh(f):
        o = olefile.OleFileIO(f); h = hashlib.sha256()
        for st in sorted(o.listdir(streams=True, storages=False)):
            n = '/'.join(st)
            if n not in VOL: h.update(n.encode()); h.update(o.openstream(n).read())
        return h.hexdigest()
    root = os.path.join(os.path.dirname(__file__), '..')
    with tempfile.TemporaryDirectory() as t:
        for sub, extra in (('l', ['--low-memory']), ('n', [])):
            subprocess.run([sys.executable, 'bin/rvt-extract'] + extra + ['--only', 'families', '--out', os.path.join(t, sub), src], cwd=root, capture_output=True, check=False)
        fl = glob.glob(t + '/l/families/**/*.rfa', recursive=True); assert fl, 'low-memory lift wrote no rfa'
        bad = [f for f in fl if not os.path.exists(f.replace('/l/', '/n/', 1)) or sh(f) != sh(f.replace('/l/', '/n/', 1))]
        import json
        assert json.load(open(t + '/l/manifest.json'))['mode']['low_memory'] is True and json.load(open(t + '/n/manifest.json'))['mode']['low_memory'] is False
        assert not bad, '%d of %d low-memory rfa differ from the normal lift, e.g. %s' % (len(bad), len(fl), bad[:2])
