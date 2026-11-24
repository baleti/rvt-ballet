"""c4x-rvtdiff 332: delete of an API-placed column with an EMPTY GCSTracker entry (synthetic write-lab grids1 2024 + Revit API column, fixture ~/c2x-diff/c4x_colgrid/after.rte; Revit twin
c4x_cgdel). Without RVTBALLET_DELETE_TRACKED=1 the product refuses (the tracker still names the column in its header parent list); with it the output is written, the gate verifies it,
the column is gone and the tracker record is 16 B shorter with its entry count -1. Heavy (about 3 GB): run alone."""
import os, subprocess, sys, tempfile
H = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
P = os.path.expanduser('~/c2x-diff/c4x_colgrid/after.rte')
if not os.path.exists(P): print('skip: fixture absent'); sys.exit(0)
d = tempfile.mkdtemp(prefix='t332-'); out = os.path.join(d, 'o.rte')
def run(extra):
    env = dict(os.environ, PYTHONPATH=H, RVTBALLET_ENABLE_DELETE='1', **extra); env.pop('RVTBALLET_DELETE_TRACKED', None) if not extra else None
    return subprocess.run([sys.executable, '-m', 'rvtballet', 'edit', P, '--delete', '301601', '-o', out], capture_output=True, text=True, env=env, cwd=H, timeout=1800)
r = run({}); assert 'refused' in r.stdout + r.stderr and not os.path.exists(out), (r.stdout, r.stderr)
r = run({'RVTBALLET_DELETE_TRACKED': '1'}); assert 'verified: 0 unexpected differences' in r.stdout, (r.stdout, r.stderr)
sys.path[:0] = [H, os.path.expanduser('~/rvt-research/edit-lab'), os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
import rvtedit
a, b = rvtedit.Edit(P), rvtedit.Edit(out)
try: b.g.e.trace(301601); raise SystemExit('column still present')
except (IndexError, KeyError, StopIteration): pass
ta, tb = bytes(a.g.template(76368)['rec']), bytes(b.g.template(76368)['rec'])
assert len(ta) - len(tb) == 16, (len(ta), len(tb))
print('delete tracked column ok')
