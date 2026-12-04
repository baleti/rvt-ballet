"""Level move (opt-in RVTBALLET_ENABLE_LEVELMOVE=1) on the synthetic cols2 .rte (local ~/c2x-cols2.rte): levels without dependents (5855, 5943) are ACCEPTED and the gate reports 0 unexpected differences, levels with placed/constrained elements (355, 2607) are REFUSED, output never written on refusal. Revit VM verdict (judge1 strict, 2024): 5855 and 5943 PASS (open clean, readback exact, only the level differs, 3966 elements). Replaces the exercised part of the HVAC level tests whose level has 423 dependents. python tests/test_level_move_cols2.py"""
import os, sys, subprocess, tempfile, shutil
S = os.path.expanduser('~/c2x-cols2.rte')
if not os.path.exists(S): print('skip: ~/c2x-cols2.rte absent (synthetic local file)'); sys.exit(0)
RB = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'bin', 'rvt-ballet'); T = tempfile.mkdtemp(); fails = []
env = dict(os.environ, RVTBALLET_ENABLE_LEVELMOVE='1', RVTBALLET_EDIT_BACKEND='rvtedit', RVTPLAT_MEM_GB='3')
try:
    for eid, want in ((5855, True), (5943, True), (355, False), (2607, False)):
        o = '%s/o%d.rte' % (T, eid); r = subprocess.run([RB, 'edit', S, '--move', str(eid), '0', '0', '1', '-o', o], capture_output=True, text=True, env=env, timeout=900); t = r.stdout + r.stderr
        ok = (r.returncode == 0 and os.path.exists(o) and 'verified: 0 unexpected differences' in t) if want else (r.returncode != 0 and not os.path.exists(o) and 'constrained to it' in t)
        print(eid, 'accepted' if want else 'refused', 'OK' if ok else 'FAIL', '' if ok else t[-200:])
        if not ok: fails.append(eid)
finally: shutil.rmtree(T, ignore_errors=True)
assert not fails, fails
print('level move cols2 ok')
