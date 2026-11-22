"""c6x-opusfams 2026-11-22: rvt_add_link on a Revit 2020 file (4-byte element ids). The ElementHeader of a pre-2024 record is id(4) + size(4) + tag(2) + count(4);
the tool read the tag and count at the 2024 offsets (12/14), took tag bytes as a dependents count and refused every 2020-2023 link with 'header layout'.
With the width-aware offsets the clone is built and the offline invariants (vcheck: CRC, frames, ids, Adler stamps, seed records preserved) hold.
Autodesk sample rst_basic 2020 (corpus), skipped when absent."""
import os, sys, glob, subprocess, tempfile, shutil
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
SRC = (sorted(glob.glob(os.path.expanduser('~/rvt-research/corpus/2020/*rst_basic*.rvt'))) or [None])[0]
VC = os.path.expanduser('~/rvt-research/write-lab/vcheck_fast.py')
def test_add_link_2020_header():
    if not SRC or not os.path.exists(VC): print('skip'); return
    d = tempfile.mkdtemp(); src = os.path.join(d, 's.rvt'); out = os.path.join(d, 'o.rvt'); shutil.copy(SRC, src); h = open(src, 'rb').read()
    try:
        r = subprocess.run([sys.executable, os.path.join(HERE, 'tools', 'rvt_add_link.py'), src, out, '--src', '1250029', '--same-file'], capture_output=True, text=True)
        assert 'header layout' not in r.stdout + r.stderr, (r.stdout + r.stderr)[-400:]
        assert r.returncode == 0 and os.path.exists(out), (r.stdout + r.stderr)[-400:]
        assert open(src, 'rb').read() == h, 'source changed'
        v = subprocess.run([sys.executable, VC, out, '--seed', src], capture_output=True, text=True)
        assert 'RESULT PASS' in v.stdout, v.stdout[-400:]
        assert 'new elements 3' in v.stdout, v.stdout[-400:]
    finally: shutil.rmtree(d, ignore_errors=True)
if __name__ == '__main__': test_add_link_2020_header(); print('OK')
