"""Edit with a FIFO as input must refuse at once (open() on a FIFO without a writer blocks forever). Fails without the S_ISREG check in cli.check_input (times out)."""
import os, sys, subprocess, tempfile
with tempfile.TemporaryDirectory() as t:
    f = os.path.join(t, 'f.rvt'); os.mkfifo(f); o = os.path.join(t, 'o.rvt')
    try: p = subprocess.run([sys.executable, '-m', 'rvtballet', 'edit', f, '-o', o, '--move', '1', '1', '0', '0'], capture_output=True, text=True, timeout=30, cwd=os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
    except subprocess.TimeoutExpired: raise AssertionError('edit hangs on a FIFO input')
    assert p.returncode != 0 and 'not a regular file' in p.stdout + p.stderr and 'Traceback' not in p.stderr and not os.path.exists(o), (p.stdout + p.stderr)[-300:]
print('ok')
