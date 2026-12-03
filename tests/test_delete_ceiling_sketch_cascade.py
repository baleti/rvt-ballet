"""c2x-opusmoves q137 (2026-12-03): a Ceiling owns its VarSketch through ExtrusionHelper like a Floor. The generic delete left the sketch
(record 301554) naming the deleted ceiling, so the survivor net refused it. RVTBALLET_DELETE_CEILING=1 routes Ceiling through the floor
sketch cascade. Base: Revit-made ceiling 301555 on the Autodesk Construction 2024 template (rvt_diff_vm addceiling, ~/c2x-diff/c2ce24).
Without the flag: refused naming the surviving sketch; with it: accepted, the ceiling and the sketch both gone. Each case in a child process."""
import os, sys, subprocess, tempfile
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
B = os.path.expanduser('~/c2x-diff/c2ce24/after.rte')
if not os.path.exists(B): print('skip'); sys.exit(0)
CHILD = r'''
import sys
from rvtballet import edit
try: out, gone = edit.apply_full(open(sys.argv[1], 'rb').read(), [edit.validate_op({'op': 'delete', 'eid': 301555})]); print('ACCEPT', ' '.join(map(str, sorted(gone))))
except edit.EditError as e: print('REFUSE', str(e)[:300])
'''
_T = tempfile.mkdtemp()
env0 = {k: v for k, v in os.environ.items() if k != 'RVTBALLET_DELETE_CEILING'}
env0.update(SAVEGATE_JOURNAL=_T + '/j', SAVEGATE_CACHE=_T + '/c', RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_DELETE='1', RVTBALLET_DELETE_ANY='1', RVT_CORE_NOCACHE='1',
            PYTHONPATH=os.pathsep.join([R] + [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]))
run = lambda extra: (subprocess.run([sys.executable, '-c', CHILD, B], capture_output=True, text=True, env=dict(env0, **extra)).stdout.strip().splitlines() or ['NONE'])[-1]
off, on = run({}), run({'RVTBALLET_DELETE_CEILING': '1'})
print('off:', off[:200]); print('on:', on[:200])
assert off.startswith('REFUSE') and '301554' in off, off
assert on.startswith('ACCEPT') and {'301554', '301555'} <= set(on.split()[1:]), on
print('OK')
