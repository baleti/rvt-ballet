"""c6x-opusfams: Revit link instance move on Revit 2020-2023 files through the product edit path (RVTBALLET_PRE2024_OPS=1, no RVTBALLET_MOVE_ANY).
Revit VM evidence (judge1 full readback, Autodesk rst_basic 2020/2021/2022/2023, link instance 1250030 +1 ft X): see ~/demo-state ledger 'move link'.
Before the widening the year gate refused every pre-2024 link move; now the edit is accepted, the output verifies with 0 unexpected differences and the source is untouched."""
import os, sys, glob, subprocess, tempfile, shutil, hashlib
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
SRC = (sorted(glob.glob(os.path.expanduser('~/rvt-research/corpus/2020/*rst_basic*.rvt'))) or [None])[0]
def test_link_move_2020():
    if not SRC: print('skip'); return
    d = tempfile.mkdtemp(); src = os.path.join(d, 's.rvt'); out = os.path.join(d, 'o.rvt'); shutil.copy(SRC, src); h = hashlib.sha256(open(src, 'rb').read()).hexdigest()
    env = dict(os.environ, RVTBALLET_PRE2024_OPS='1', RVTPLAT_MEM_GB=os.environ.get('RVTPLAT_MEM_GB', '3.8')); env.pop('RVTBALLET_MOVE_ANY', None)
    try:
        r = subprocess.run([os.path.join(HERE, 'rvt-ballet'), 'edit', src, '-o', out, '--move', '1250030', '1', '0', '0'], capture_output=True, text=True, env=env)
        t = r.stdout + r.stderr
        assert 'link instance move is only verified' not in t, t[-300:]
        assert 'verified: 0 unexpected differences' in t and os.path.exists(out), t[-300:]
        assert hashlib.sha256(open(src, 'rb').read()).hexdigest() == h
    finally: shutil.rmtree(d, ignore_errors=True)
if __name__ == '__main__': test_link_move_2020(); print('OK')
