"""rvt_dup_owner_type: a kill -9 of the tool must also stop its build steps (queue 90, c3x-opusdiag 11-29).

Before the fix the cascade / episode / vcheck children kept running as orphans for minutes after the parent
was SIGKILLed (measured on the 2025 Electrical sample: still alive 125 s later, writing the dupown_ build dir).
The tool now starts every step through _run(), which sets PR_SET_PDEATHSIG=SIGKILL in the child.
This test takes _pdeath/_run from the tool source, runs a parent that starts a long child through _run,
SIGKILLs the parent and checks the child is gone. Linux only."""
import ast, os, signal, subprocess, sys, textwrap, time
import pytest

TOOL = os.path.join(os.path.dirname(__file__), '..', 'tools', 'rvt_dup_owner_type.py')

@pytest.mark.skipif(not sys.platform.startswith('linux'), reason='prctl is Linux only')
def test_child_dies_with_killed_parent(tmp_path):
    tree = ast.parse(open(TOOL).read())
    fns = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in ('_pdeath', '_run')]
    assert {f.name for f in fns} == {'_pdeath', '_run'}, 'tool must start its steps through _run with a parent-death signal'
    src = 'import os, subprocess, sys\n' + '\n'.join(ast.get_source_segment(open(TOOL).read(), f) for f in fns)
    pidf = tmp_path / 'child.pid'
    prog = src + textwrap.dedent(f'''
        import threading
        def go(): _run([sys.executable, '-c', 'import os,sys,time; open(sys.argv[1],"w").write(str(os.getpid())); time.sleep(120)', {str(pidf)!r}])
        threading.Thread(target=go, daemon=True).start()
        import time; time.sleep(120)
    ''')
    parent = subprocess.Popen([sys.executable, '-c', prog])
    for _ in range(100):
        if pidf.exists() and pidf.read_text(): break
        time.sleep(0.1)
    child = int(pidf.read_text())
    os.kill(parent.pid, signal.SIGKILL); parent.wait()
    for _ in range(50):
        try:
            os.kill(child, 0)
        except ProcessLookupError:
            return
        # a zombie reparented to init/subreaper counts as dead
        try:
            if open('/proc/%d/stat' % child).read().split(')')[1].split()[0] == 'Z': return
        except FileNotFoundError:
            return
        time.sleep(0.1)
    os.kill(child, signal.SIGKILL)
    pytest.fail('build step %d survived the SIGKILLed parent (orphan)' % child)
