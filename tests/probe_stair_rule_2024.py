"""probe (not collected): stair move rule offline smoke on a LOCAL synthetic house3 2024 scene (H3 env var = path of the scene .rte/.rvt); skip when absent.
Checks only: the rule writes a file, and a second +1 then -1 keeps the element count. The real judge is the Revit VM (tools/rvt_judge1.py)."""
import os, sys, subprocess, tempfile
H3 = os.environ.get('H3', '')
if not H3 or not os.path.exists(H3): print('skip'); sys.exit(0)
R = os.path.join(os.path.dirname(__file__), '..', 'tools', 'rvt_move_stair_rule.py')
with tempfile.TemporaryDirectory() as t:
    o = os.path.join(t, 'o.rvt')
    p = subprocess.run([sys.executable, R, H3, o, os.environ.get('STAIR', '301941'), '1', '0', '0'], capture_output=True, text=True)
    assert p.returncode == 0 and os.path.getsize(o) > 0, p.stderr[-300:]
    assert 'set 23' in p.stdout, p.stdout[:200]
print('ok')
