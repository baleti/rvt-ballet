"""change_type of a wall-hosted instance is refused unless RVTBALLET_CHANGETYPE_HOSTED=1 (c6x-rvtwrite 126): in the Revit 2026 VM the Revit-made twin re-cut the host wall (Volume 445.31 -> 443.77) while our record-only swap left it stale.
Needs a LOCAL synthetic 2026 scene: env S26 (default ~/c6x-tmp/s26.rte, window 303696 hosted by 303689, symbol 19018); skipped when absent. Fails without the guard (the edit was written)."""
import os, sys, subprocess, tempfile
os.environ['RVTBALLET_CHANGETYPE_RESEARCH'] = '1'      # change_type is research-only since 2026-11-28 (stale geometry, VM); this test exercises the op's own guards/machinery
S = os.environ.get('S26', os.path.expanduser('~/c6x-tmp/s26.rte'))
if not os.path.exists(S): print('skip'); sys.exit(0)
root = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
def run(out, **kw):
    e = dict(os.environ, RVTBALLET_ENABLE_CHANGETYPE='1', RVTBALLET_CHANGETYPE_DERIVED_INST='1', RVTBALLET_CHANGETYPE_JOINED='1', **kw); e.pop('RVTBALLET_CHANGETYPE_HOSTED', None) if 'RVTBALLET_CHANGETYPE_HOSTED' not in kw else None
    return subprocess.run([sys.executable, '-m', 'rvtballet', 'edit', S, '-o', out, '--change-type', '303696', '19018'], capture_output=True, text=True, env=e, cwd=root, timeout=280)
with tempfile.TemporaryDirectory() as t:
    o = os.path.join(t, 'o.rte'); p = run(o)
    assert p.returncode != 0 and 'is hosted by element 303689' in p.stdout + p.stderr and not os.path.exists(o), (p.stdout + p.stderr)[-300:]
    p = run(o, RVTBALLET_CHANGETYPE_HOSTED='1'); assert p.returncode == 0 and os.path.exists(o), (p.stdout + p.stderr)[-300:]
print('ok')
