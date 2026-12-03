"""A44: two moves in one edit, the first valid (TextNote 302048 +1 ft, synthetic 2024 house3) and the second refused (nonexistent id, then NaN delta).
Required: rc != 0, no output file, input byte-identical. Run: python tests/test_move_two_ops_second_refused.py"""
import os, sys, hashlib, tempfile, shutil, subprocess
S = os.path.expanduser('~/rvt-research/write-lab/scenes/2024_house3.rte')
if not os.path.exists(S): print('skipped'); sys.exit(0)
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'bin', 'rvt-ballet')
def test_second_refused():
    T = tempfile.mkdtemp(); p = f'{T}/in.rte'; shutil.copy(S, p); h = hashlib.sha256(open(p, 'rb').read()).hexdigest()
    env = dict(os.environ, RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_SNAPSHOT_CACHE='0', RVT_CORE_NOCACHE='1'); res = {}
    for k, second in {'noid': ['--move', '999999999', '1', '0', '0'], 'nan': ['--move', '302048', 'nan', '0', '0']}.items():
        o = f'{T}/{k}.out.rte'
        r = subprocess.run([BIN, 'edit', p, '--move', '302048', '1', '0', '0'] + second + ['-o', o], capture_output=True, text=True, timeout=900, env=env)
        res[k] = (r.returncode, os.path.exists(o), (r.stderr or r.stdout)[-160:])
        assert r.returncode != 0 and not os.path.exists(o), (k, res[k])
        assert hashlib.sha256(open(p, 'rb').read()).hexdigest() == h, k + ': input modified'
    shutil.rmtree(T); print(res)
if __name__ == '__main__': test_second_refused()
