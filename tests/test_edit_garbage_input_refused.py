"""edit on garbage inputs (text file, empty file, bare CFB signature, input given as output): every case refuses cleanly (rc != 0, no traceback), writes no output and leaves the input byte-identical. Scene-free (c6x-rvtwrite 2026-11-25)."""
import os, sys, subprocess, tempfile, hashlib
sha = lambda f: hashlib.sha256(open(f, 'rb').read()).hexdigest()
root = os.path.join(os.path.dirname(__file__), '..')
CFB = bytes.fromhex('d0cf11e0a1b11ae1')
cases = {'text.rvt': b'this is not a revit file\n' * 50, 'empty.rvt': b'', 'magic.rvt': CFB, 'magicpad.rvt': CFB + bytes(4096), 'rand.rvt': bytes(range(256)) * 64}
with tempfile.TemporaryDirectory() as t:
    for name, data in cases.items():
        src = os.path.join(t, name); open(src, 'wb').write(data); h = sha(src); out = os.path.join(t, 'out_' + name)
        for ops in (['--move', '5', '1', '0', '0'], ['--delete', '5']):
            p = subprocess.run([sys.executable, '-m', 'rvtballet', 'edit', src, '-o', out] + ops, capture_output=True, text=True, cwd=root, timeout=120)
            txt = p.stdout + p.stderr
            assert p.returncode != 0, (name, ops, 'accepted garbage', txt[-200:])
            assert 'Traceback' not in txt, (name, ops, txt[-300:])
            assert not os.path.exists(out), (name, ops, 'output created')
            assert sha(src) == h, (name, ops, 'input changed')
    # input given as output
    src = os.path.join(t, 'same.rvt'); open(src, 'wb').write(cases['text.rvt']); h = sha(src)
    p = subprocess.run([sys.executable, '-m', 'rvtballet', 'edit', src, '-o', src, '--move', '5', '1', '0', '0'], capture_output=True, text=True, cwd=root, timeout=120)
    assert p.returncode != 0 and 'Traceback' not in p.stdout + p.stderr and sha(src) == h, (p.returncode, (p.stdout + p.stderr)[-200:])
print('ok')
