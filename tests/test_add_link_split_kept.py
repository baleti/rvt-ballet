"""c6x-opusfams 2026-11-25: rvt_add_link keeps a split first partition member when every frame agrees with the payload model
(same rule as rvt_add_clone, c5x-opusdiag 2026-11-22). Revit 2023 VM evidence: Autodesk rst_basic 2023, link type 1250029 cloned,
judge1 PASS (open clean, 3 new ids present, untouched 100% identical, of_al2023b_fixedfinal, output sha256 69a627a668d5...).
Before: the unconditional 2026-11-08 refusal ('first member was split') rejected it. Strict mode (RVT_ADD_SPLIT_STRICT=1) still refuses.
Needs the local corpus (~/rvt-research/corpus/2023/*rst_basic*); about 2 min per case."""
import os, sys, glob, hashlib, subprocess, tempfile, shutil
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
TOOL = os.path.join(HERE, 'tools', 'rvt_add_link.py')
SRC = (sorted(glob.glob(os.path.expanduser('~/rvt-research/corpus/2023/*rst_basic*.rvt'))) or [None])[0]
VM_PASS_SHA = '69a627a668d5'


def _run(extra):
    d = tempfile.mkdtemp(); out = os.path.join(d, 'o.rvt')
    env = dict(os.environ, PYTHONPATH=os.path.expanduser('~/rvt-research/write-lab'), **extra)
    for k in ('RVT_ADD_LAYOUT_FORCE',) + (() if 'RVT_ADD_SPLIT_STRICT' in extra else ('RVT_ADD_SPLIT_STRICT',)): env.pop(k, None)
    r = subprocess.run([sys.executable, TOOL, SRC, out, '--src', '1250029', '--same-file'], capture_output=True, text=True, env=env)
    return r, out, d


def test_split_kept_and_equals_vm_pass_bytes():
    if not SRC: print('skip'); return
    h = hashlib.sha256(open(SRC, 'rb').read()).hexdigest(); r, out, d = _run({})
    try:
        t = r.stdout + r.stderr
        assert r.returncode == 0 and 'frames consistent with the model: kept' in t, t[-400:]
        assert hashlib.sha256(open(out, 'rb').read()).hexdigest().startswith(VM_PASS_SHA)
        assert hashlib.sha256(open(SRC, 'rb').read()).hexdigest() == h
    finally: shutil.rmtree(d, ignore_errors=True)


def test_split_refused_in_strict_mode():
    if not SRC: print('skip'); return
    r, out, d = _run({'RVT_ADD_SPLIT_STRICT': '1'})
    try:
        assert r.returncode != 0 and 'first member was split' in r.stdout + r.stderr and not os.path.exists(out)
    finally: shutil.rmtree(d, ignore_errors=True)


if __name__ == '__main__': test_split_kept_and_equals_vm_pass_bytes(); test_split_refused_in_strict_mode(); print('OK')
