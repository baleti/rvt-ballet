"""edit on a missing input: exit code 2, 'file not found', and no output file is created (c6x-rvtwrite 2026-11-25; scene-free, runs anywhere)."""
import os, sys, subprocess, tempfile
with tempfile.TemporaryDirectory() as t:
    out = os.path.join(t, 'o.rvt'); miss = os.path.join(t, 'nope.rvt')
    for ops in (['--move', '5', '1', '0', '0'], ['--move', '5', 'nan', '0', '0'], ['--rotate', '5', '90'], ['--delete', '5'], ['--change-type', '5', '6']):
        p = subprocess.run([sys.executable, '-m', 'rvtballet', 'edit', miss, '-o', out] + ops, capture_output=True, text=True, cwd=os.path.join(os.path.dirname(__file__), '..'), timeout=120)
        assert p.returncode == 2 and 'file not found' in (p.stdout + p.stderr), (ops, p.returncode, (p.stdout + p.stderr)[-200:])
        assert not os.path.exists(out), ('output created for a missing input', ops)
        assert os.listdir(t) == [], os.listdir(t)
print('ok')
