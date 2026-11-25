"""c6x-opusfams: a CAD import (ImportInstance) move on a Revit 2020 file is refused by the product edit path, source untouched.
Revit VM evidence: Autodesk rst_basic 2020 import 1382841 +1 ft X, our output flaps beam 1176633 between opens, Revit's own move is stable
(ledger 'edit CAD link' 2020 FAIL). Before the fix the edit was accepted ('accepted [supported]')."""
import os, glob, subprocess, tempfile, shutil, hashlib
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
SRC = (sorted(glob.glob(os.path.expanduser('~/rvt-research/corpus/2020/*rst_basic*.rvt'))) or [None])[0]
def test_import_move_2020_refused():
    if not SRC: print('skip'); return
    d = tempfile.mkdtemp(); src = os.path.join(d, 's.rvt'); out = os.path.join(d, 'o.rvt'); shutil.copy(SRC, src); h = hashlib.sha256(open(src, 'rb').read()).hexdigest()
    env = dict(os.environ, RVTBALLET_PRE2024_OPS='1', RVTPLAT_MEM_GB=os.environ.get('RVTPLAT_MEM_GB', '3')); env.pop('RVTBALLET_MOVE_ANY', None)
    try:
        r = subprocess.run([os.path.join(HERE, 'rvt-ballet'), 'edit', src, '-o', out, '--move', '1382841', '1', '0', '0'], capture_output=True, text=True, env=env)
        t = r.stdout + r.stderr
        assert 'ImportInstance) move is refused on Revit 2020' in t, t[-400:]
        assert not os.path.exists(out), 'output written'
        assert hashlib.sha256(open(src, 'rb').read()).hexdigest() == h
    finally: shutil.rmtree(d, ignore_errors=True)
if __name__ == '__main__': test_import_move_2020_refused(); print('OK')
