"""c6x-rvtwrite: ADD tools never write over the base and leave no .part file; skipped without the local witness files."""
import os, subprocess, sys, shutil, tempfile, hashlib
H = os.path.expanduser('~'); T = os.path.dirname(os.path.abspath(__file__)) + '/../tools/'; W = H + '/c6x-tmp/witness/'
if not all(os.path.exists(W + n) for n in ('A.rvt', 'text.rvt')): print('skip'); sys.exit(0)
d = tempfile.mkdtemp(); b = d + '/b.rvt'; shutil.copy(W + 'A.rvt', b); h = hashlib.sha256(open(b, 'rb').read()).hexdigest()
r = subprocess.run([sys.executable, T + 'rvt_add_text_gen.py', b, W + 'text.rvt', '1028040', '1', '1', 'x', b], capture_output=True, text=True)
ok = r.returncode != 0 and hashlib.sha256(open(b, 'rb').read()).hexdigest() == h and not os.path.exists(b + '.part')
print('ok' if ok else 'FAILED'); sys.exit(0 if ok else 1)
