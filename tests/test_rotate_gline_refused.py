"""c4x-rvtdiff 323: rotate of a LINE-BASED family instance (Autodesk Facades 2024 sample, 976108: own GLine location line) is refused (Revit-made rotate is a no-op, writer would leave the line stale).
The guard is the only thing refusing: with RVTEDIT_ROTATE_LINEBASED=1 the same call is NOT refused for that reason (proves the test fails without the guard). Heavy: run alone."""
import os, subprocess, sys, tempfile
H = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
F = os.path.expanduser('~/rvtfix/corpus/2024/46_Snowdon_Towers_Sample_Facades.rvt')
if not os.path.exists(F): print('skip: sample absent'); sys.exit(0)
d = tempfile.mkdtemp(prefix='t323-')
def run(env2, o):
    return subprocess.run([sys.executable, '-m', 'rvtballet', 'edit', F, '--rotate', '976108', '30', '-o', os.path.join(d, o)], capture_output=True, text=True, env=dict(os.environ, PYTHONPATH=H, **env2), cwd=H, timeout=3000)
r = run({}, 'a.rvt'); t = r.stdout + r.stderr
assert 'line-based family instance 976108 refused' in t and not os.path.exists(os.path.join(d, 'a.rvt')), t[-400:]
r = run({'RVTEDIT_ROTATE_LINEBASED': '1'}, 'b.rvt'); t = r.stdout + r.stderr
assert 'line-based family instance 976108 refused' not in t, t[-400:]
print('line-based rotate refusal ok')
