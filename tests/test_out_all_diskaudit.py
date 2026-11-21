import os, subprocess, sys, pathlib, pytest
ROOT = pathlib.Path(__file__).parent.parent
@pytest.mark.skipif(not os.environ.get('RVTX_FRESH') or not (ROOT / 'out' / 'all').is_dir(), reason='opt-in: RVTX_FRESH=1 and local out/all')
def test_every_year_diskaudit_clean():
    bad = []
    for y in sorted((ROOT / 'out' / 'all').iterdir()):
        if (y / 'manifest.json').is_file():
            r = subprocess.run([sys.executable, str(ROOT / 'tools' / 'diskaudit.py'), str(y)], capture_output=True, text=True)
            if r.returncode: bad.append((y.name, r.stdout.strip().splitlines()[-1]))
    assert not bad, bad
