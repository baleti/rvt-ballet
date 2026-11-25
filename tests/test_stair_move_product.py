"""Stair move through the PRODUCT path (rvt-ballet edit --move), 2024 plan moves, opt-in RVTBALLET_ENABLE_STAIRMOVE=1.
Needs a LOCAL synthetic 2024 scene with a stair: env H3 (path .rvt) and STAIR (element id, default 301941); skipped when absent.
Fails without the c6x-rvtwrite fix (benign dependents + gate outline/zone witness): the product used to refuse with
'depends on the stair' / 'no readable displacement witness'. Optional JUDGED = a Revit-VM-judged output; the product output must be byte-identical."""
import os, sys, subprocess, tempfile, hashlib
H3 = os.environ.get('H3', '')
if not H3 or not os.path.exists(H3): print('skip'); sys.exit(0)
STAIR = os.environ.get('STAIR', '301941')
def run(env_on, out, *a):
    e = dict(os.environ); e.pop('RVTBALLET_ENABLE_STAIRMOVE', None)
    if env_on: e['RVTBALLET_ENABLE_STAIRMOVE'] = '1'
    return subprocess.run([sys.executable, '-m', 'rvtballet', 'edit', H3, '-o', out, '--move', STAIR, *a], capture_output=True, text=True, env=e)
with tempfile.TemporaryDirectory() as t:
    o = os.path.join(t, 'o' + os.path.splitext(H3)[1])
    p = run(False, o, '1', '1', '0')
    assert p.returncode != 0 and not os.path.exists(o), 'default must refuse: ' + p.stdout[-200:]
    p = run(True, o, '1', '1', '0')
    assert p.returncode == 0 and 'verified: 0 unexpected differences' in p.stdout, (p.stdout + p.stderr)[-400:]
    p2 = run(True, os.path.join(t, 'z' + os.path.splitext(H3)[1]), '1', '1', '5')      # dz is not witnessed: refused
    assert p2.returncode != 0 and 'nothing changed' in (p2.stdout + p2.stderr), (p2.stdout + p2.stderr)[-300:]
    J = os.environ.get('JUDGED', '')
    if J and os.path.exists(J):
        h = lambda f: hashlib.sha256(open(f, 'rb').read()).hexdigest()
        assert h(o) == h(J), 'product output differs from the VM-judged file'
print('ok')
