"""The edit backend (rvt-research edit-lab/rvtedit.py, rvtgen_e.py) must import write-lab modules from ITS OWN checkout, not a hardcoded
~/rvt-research. c5x-opusyears 2026-11-22: on remote-host (a second checkout with a newer write-lab) every edit died with
AttributeError rvtw.GZ_CAP because rvtgen_e pulled wlpart from the other tree; a version mix that happens to import could write with mismatched code.
No sample needed: copies the .py files of edit-lab and write-lab to a temp tree and imports from there."""
import os, sys, glob, shutil, subprocess, tempfile
R = os.environ.get('RVT_READER_DIR') or os.path.expanduser('~/rvt-research')

def test_imports_stay_in_own_tree():
    if not os.path.isfile(os.path.join(R, 'edit-lab', 'rvtedit.py')): print('skip: no rvt-research'); return
    t = tempfile.mkdtemp()
    try:
        for sub in ('edit-lab', 'write-lab'):
            os.makedirs(os.path.join(t, sub))
            for f in glob.glob(os.path.join(R, sub, '*.py')): shutil.copy(f, os.path.join(t, sub))
        code = ("import sys; sys.path.insert(0, %r); sys.path.append(%r)\n"      # the real tree LAST: only for modules outside edit-lab/write-lab
                "import rvtedit, rvtgen_e, wlpart, rvtw\n"
                "print(wlpart.__file__); print(rvtw.__file__); print(rvtgen_e.__file__)") % (os.path.join(t, 'edit-lab'), R)
        r = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, timeout=300, cwd=t)
        assert r.returncode == 0, r.stderr[-600:]
        files = r.stdout.split()
        bad = [f for f in files if not os.path.realpath(f).startswith(os.path.realpath(t))]
        assert not bad, 'write-lab modules imported from another tree: %s' % bad
        print('OK', files)
    finally: shutil.rmtree(t, ignore_errors=True)

if __name__ == '__main__': test_imports_stay_in_own_tree()
