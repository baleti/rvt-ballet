"""Staleness guard: a fresh lift of a small local sample must equal out/all/<year> in its content streams.
Opt-in (RVTX_FRESH=1, about 2 minutes per year); skipped when the corpus or out/all is absent.
Volatile streams (BasicFileInfo, Global/History, PartAtom, Global/DocumentIncrementTable) are ignored.
Why: out/all/2025 once held 39 Rebar Shape rfa written before a fix that Revit 2026 rejected while the manifest said validated."""
import glob, hashlib, os, subprocess, sys, tempfile, pytest
olefile = pytest.importorskip('olefile')
VOL = ('BasicFileInfo', 'Global/History', 'PartAtom', 'Global/DocumentIncrementTable')
def sh(f):
    o = olefile.OleFileIO(f); h = hashlib.sha256()
    for st in sorted(o.listdir(streams=True, storages=False), key=lambda x: '/'.join(x)):
        n = '/'.join(st)
        if n not in VOL: h.update(n.encode()); h.update(o.openstream(n).read())
    return h.hexdigest()
CASES = [('2023', '36_rst_basic_sample_project.rvt'), ('2022', '30_rst_basic_sample_project.rvt'), ('2019', '12_rst_basic_sample_project.rvt'), ('2024', '43_Snowdon_Towers_Sample_Structural.rvt'), ('2017', '00_rst_basic_sample_project.rvt'), ('2018', '06_rst_basic_sample_project.rvt'), ('2020', '18_rst_basic_sample_project.rvt'), ('2021', '24_rst_basic_sample_project.rvt'), ('2026', '55_Snowdon_Towers_Sample_Structural.rvt'), ('2025', '49_Snowdon_Towers_Sample_Structural.rvt')]
@pytest.mark.parametrize('year,name', CASES)
def test_out_all_fresh(year, name):
    SRC = os.path.expanduser('~/rvtfix/corpus/%s/%s' % (year, name)); OUT = 'out/all/' + year
    if os.environ.get('RVTX_FRESH') != '1' or not os.path.exists(SRC) or not os.path.isdir(OUT):
        pytest.skip('opt-in; needs local corpus and out/all/' + year)
    with tempfile.TemporaryDirectory() as t:
        subprocess.run([sys.executable, 'bin/rvt-extract', '--only', 'families', '--out', t, SRC], capture_output=True, check=False)
        fs = glob.glob(t + '/families/**/*.rfa', recursive=True)
        assert fs, 'lift wrote no rfa (vacuous pass refused)'
        stale = []
        for f in fs:
            g = os.path.join(OUT, os.path.relpath(f, t))
            if not os.path.exists(g) or sh(f) != sh(g): stale.append(os.path.relpath(f, t))
        assert not stale, 'out/all/%s is stale vs HEAD: %d files e.g. %s' % (year, len(stale), stale[:3])
