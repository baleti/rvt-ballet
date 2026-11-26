"""set_num of a parameter that has NO stored Double on the element says so ('is not stored as a Double value ... nothing to edit in place') instead of the misleading 'need exactly 1; give pid'. Local synthetic 2026 scene (env S26, default ~/c6x-tmp/s26.rte, level 355 'Computation Height'); skipped when absent. Fails without the message change."""
import os, sys, subprocess, tempfile
S = os.environ.get('S26', os.path.expanduser('~/c6x-tmp/s26.rte'))
if not os.path.exists(S): print('skip'); sys.exit(0)
with tempfile.TemporaryDirectory() as t:
    o = os.path.join(t, 'o.rte')
    p = subprocess.run([sys.executable, '-m', 'rvtballet', 'edit', S, '-o', o, '--set-num', '355', 'Computation Height', '0.5'], capture_output=True, text=True, timeout=280, cwd=os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
    out = p.stdout + p.stderr
    assert p.returncode != 0 and not os.path.exists(o) and 'is not stored as a Double value' in out and 'give pid' not in out, out[-400:]
print('ok')
