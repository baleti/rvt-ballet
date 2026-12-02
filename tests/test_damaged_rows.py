"""A project with a damaged gzip member must flag every written family row (from_damaged_source) and the manifest (source_damaged), exit 3.
Opt-in (RVTX_FRESH=1, about 2 minutes, local Autodesk 2017 rst_basic sample)."""
import glob, json, os, subprocess, sys, pytest
olefile = pytest.importorskip('olefile')


def test_damaged_source_rows_flagged(tmp_path):
    src = (sorted(glob.glob(os.path.expanduser('~/rvtfix/corpus/2017/*rst_basic*.rvt'))) or [None])[0]
    if os.environ.get('RVTX_FRESH') != '1' or not src:
        pytest.skip('opt-in; needs the local 2017 sample')
    a = tmp_path / 'a.rvt'; a.write_bytes(open(src, 'rb').read())
    o = olefile.OleFileIO(str(a)); n = '/'.join([x for x in o.listdir(streams=True) if x[0].startswith('Partitions')][0])
    ent = o.direntries[o._find(n)]; off = (ent.isectStart + 1) * o.sectorsize + o.sectorsize // 2; o.close()
    b = bytearray(a.read_bytes()); b[off] ^= 0x55; a.write_bytes(bytes(b))
    root = os.path.join(os.path.dirname(__file__), '..')
    p = subprocess.run([sys.executable, 'bin/rvt-extract', '--only', 'families', '--out', str(tmp_path / 'o'), str(a)], cwd=root, capture_output=True, text=True, env=dict(os.environ, RVT_CORE_NOCACHE='1'))
    assert p.returncode == 3, p.stderr[-300:]
    m = json.load(open(tmp_path / 'o' / 'manifest.json'))
    assert m.get('source_damaged')
    rows = [r['rfa'] for r in m['families'] if isinstance(r.get('rfa'), dict) and r['rfa'].get('status') == 'written']
    assert rows and all(r.get('from_damaged_source') for r in rows)
