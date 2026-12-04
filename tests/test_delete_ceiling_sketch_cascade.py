"""c2x-opusmoves q137/q138/q141: a Ceiling owns its VarSketch through ExtrusionHelper like a Floor. The generic delete left the sketch naming
the deleted ceiling, so the survivor net refused it. Ceiling delete now goes through the floor sketch cascade BY DEFAULT on 2024-2026
(Revit's own delete set == ours, 7 ids, and judge1 strict PASS on Construction + Precast CHS + CSY templates per year).
Bases: Revit-made ceilings on the Autodesk Construction templates (rvt_diff_vm addceiling, ~/c2x-diff/c2ce24/25/26).
Without any research override: accepted, ceiling + sketch gone. RVTBALLET_DELETE_CEILING=0: refused naming the surviving sketch."""
import os, sys, subprocess, tempfile
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
CASES = [('~/c2x-diff/c2ce24/after.rte', 301555, 301554), ('~/c2x-diff/c2ce25/after.rte', 302646, 302645), ('~/c2x-diff/c2ce26/after.rte', 303689, 303688)]
CHILD = r'''
import sys
from rvtballet import edit
try: out, gone = edit.apply_full(open(sys.argv[1], 'rb').read(), [edit.validate_op({'op': 'delete', 'eid': int(sys.argv[2])})]); print('ACCEPT', ' '.join(map(str, sorted(gone))))
except edit.EditError as e: print('REFUSE', str(e)[:300])
'''
_T = tempfile.mkdtemp()
env0 = {k: v for k, v in os.environ.items() if k not in ('RVTBALLET_DELETE_CEILING', 'RVTBALLET_DELETE_ANY', 'RVTBALLET_DELETE_YEAR_ANY')}
env0.update(SAVEGATE_JOURNAL=_T + '/j', SAVEGATE_CACHE=_T + '/c', RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_DELETE='1', RVT_CORE_NOCACHE='1',
            PYTHONPATH=os.pathsep.join([R] + [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]))
def run(f, cid, extra):
    return (subprocess.run([sys.executable, '-c', CHILD, f, str(cid)], capture_output=True, text=True, env=dict(env0, **extra)).stdout.strip().splitlines() or ['NONE'])[-1]
ran = 0
for f, cid, sk in CASES:
    f = os.path.expanduser(f)
    if not os.path.exists(f): print('skip', f); continue
    on = run(f, cid, {}); print(os.path.basename(os.path.dirname(f)), 'default:', on[:160])
    assert on.startswith('ACCEPT') and {str(cid), str(sk)} <= set(on.split()[1:]), on
    ran += 1
f = os.path.expanduser(CASES[0][0])
if os.path.exists(f):
    off = run(f, CASES[0][1], {'RVTBALLET_DELETE_CEILING': '0'}); print('off:', off[:160])
    assert off.startswith('REFUSE') and str(CASES[0][2]) in off, off
print('OK' if ran else 'skip')
