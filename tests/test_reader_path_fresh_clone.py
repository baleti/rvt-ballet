"""One-repo layout: on a fresh clone (no private lab dir in $HOME) the edit layer still needs the reader modules (rvt_xcache for the
hosted/host map of _hosted_on). rvtfile._paths must fall back to the repo's own reader/ dir. Runs with an empty fake HOME; no model files."""
import os, sys, subprocess, tempfile
R = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
code = "import sys; sys.path.insert(0, %r)\nfrom rvtballet import rvtfile; rvtfile._paths()\nimport rvt_xcache; print('ok', hasattr(rvt_xcache, 'get_x_ro'))" % R
with tempfile.TemporaryDirectory() as h:
    env = {k: v for k, v in os.environ.items() if k not in ('RVT_READER_DIR', 'PYTHONPATH')}; env['HOME'] = h; env['PYTHONUSERBASE'] = os.environ.get('PYTHONUSERBASE', os.path.expanduser('~/.local'))      # keep installed deps (numpy) visible
    r = subprocess.run([sys.executable, '-c', code], cwd=h, env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL)
print((r.stdout + r.stderr)[-400:])
assert r.returncode == 0 and r.stdout.startswith('ok True'), 'reader modules not importable on a fresh clone'
print('pass')
