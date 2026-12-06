"""c7x-opusmoves queue 196: SAVE AS onto an EXISTING target (overwrite=True), SIGKILL at every os.fsync/replace/rename/unlink/link
call of the save (deterministic; queue 170 used timed kills and landed only 2 of 6). After each kill:
  - the source is byte-identical (SAVE AS never touches it),
  - the target is either its old bytes or the complete new bytes of an unkilled reference run, never anything else,
  - a clean SAVE AS afterwards succeeds and gives the reference bytes (no stale temp blocks it).
Base: a Revit-made floor on an Autodesk 2024 template (local twin c2fl24, kept local), op = default floor move +1 ft; the old target is
a copy of a different template file. Skips when absent. Child memory follows RVTPLAT_MEM_GB. RVT_TEST_TIMEOUT=14400."""
import os, sys, hashlib, subprocess, tempfile, shutil, signal, json
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
SRC = os.path.expanduser(os.environ.get('Q196_BASE', '~/c2x-diff/c2fl24/after.rte'))
OLD = os.path.expanduser(os.environ.get('Q196_OLD', '~/c2x-diff/c2fl24/base.rte'))
OP = json.loads(os.environ.get('Q196_OP', '{"op": "move", "eid": 301555, "dx": 1, "dy": 0, "dz": 0}'))
if not (os.path.isfile(SRC) and os.path.isfile(OLD)): print('skip'); sys.exit(0)
CH = r'''
import sys, os, time, json
here, src, dest, stop, op = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), json.loads(sys.argv[5]); sys.path.insert(0, here)
os.environ.setdefault('RVTBALLET_EDIT_BACKEND', 'rvtedit')      # as the product CLI does (rvtballet/editcli.py)
from rvtballet import save
ss = save.SaveSessions(); ss.doc("m1", src); save.add_edit(ss, "m1", src, op)
n = [0]
def wrap(name):
    f = getattr(os, name)
    def g(*a, **k):
        n[0] += 1; print("CALL", n[0], name, flush=True)
        if n[0] == stop: time.sleep(900)
        return f(*a, **k)
    setattr(os, name, g)
for nm in ("fsync", "replace", "rename", "unlink", "link"): wrap(nm)
try: save.save_as(ss, "m1", src, dest, overwrite=True); print("SAVED", flush=True)
except BaseException as e: print("REFUSED", type(e).__name__, str(e)[:200].replace(chr(10), " "), flush=True)
'''
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest() if os.path.isfile(p) else None
env = dict(os.environ, RVT_CORE_NOCACHE='1', RVTPLAT_MEM_GB=os.environ.get('RVTPLAT_MEM_GB', '3.2'))
for k in ('RVTBALLET_MOVE_ANY', 'RVTBALLET_EDIT_BACKEND'): env.pop(k, None)
hs, ho = sha(SRC), sha(OLD)
T = tempfile.mkdtemp(prefix='q196-')


def run(stop):
    w = tempfile.mkdtemp(dir=T); d = os.path.join(w, 'target' + os.path.splitext(SRC)[1]); shutil.copy(OLD, d)
    env2 = dict(env, SAVEGATE_JOURNAL=os.path.join(w, 'j'), SAVEGATE_CACHE=os.path.join(w, 'c'))
    pr = subprocess.Popen([sys.executable, '-c', CH, R, SRC, d, str(stop), json.dumps(OP)], cwd=R, env=env2, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, stdin=subprocess.DEVNULL)
    calls, killed = [], False
    for line in pr.stdout:
        calls.append(line.strip())
        if stop and line.startswith('CALL %d ' % stop): pr.send_signal(signal.SIGKILL); killed = True; break
    pr.wait(); return w, d, calls, killed, env2


try:
    w, d, calls, _, _ = run(0)
    assert any(c.startswith('SAVED') for c in calls), ('reference SAVE AS did not save', calls[-3:])
    ref = sha(d); assert ref not in (None, ho), 'reference target unchanged'
    total = len([c for c in calls if c.startswith('CALL ')]); assert total > 0, ('no wrapped call in the reference save', calls[:5])
    print('reference: %d calls' % total, [c.split()[2] for c in calls if c.startswith('CALL ')])
    bad, res = [], []
    for k in range(1, total + 1):
        w, d, calls, killed, env2 = run(k)
        assert sha(SRC) == hs, ('SOURCE CHANGED', k)
        st = {ho: 'old', ref: 'new'}.get(sha(d), 'PARTIAL/OTHER' if os.path.exists(d) else 'MISSING')
        name = calls[-1].split()[2] if killed else '?'
        if st not in ('old', 'new'): bad.append((k, name, st))
        # clean re-save after the kill: must succeed and give the reference bytes
        pr = subprocess.run([sys.executable, '-c', CH, R, SRC, d, '0', json.dumps(OP)], cwd=R, env=env2, capture_output=True, text=True,
                            stdin=subprocess.DEVNULL)
        if 'SAVED' not in pr.stdout or sha(d) != ref: bad.append((k, name, 'clean re-save failed', pr.stdout[-200:]))
        res.append((k, name, killed, st)); print('kill', k, name, 'killed' if killed else 'not reached', st, flush=True)
        shutil.rmtree(w, True)
    assert not bad, ('SEVERITY 1: target damaged or unrecoverable after a kill', bad)
    print('pass', len(res), 'kill points')
finally:
    shutil.rmtree(T, ignore_errors=True)
