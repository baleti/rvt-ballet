"""Line-based family instance move (Facades 2024 976108): Revit shifts GLine.m_origin together with Trf.m_or (q312 sweep); the writer must too.
Heavy (52 MB file, minutes); skipped when the sample is absent. Fails with RVTEDIT_MOVE_GLINE=0."""
Needs about 5 GB RAM (the save gate refuses below RVTPLAT_MEM_GB; with 4.5 GB it was OOM-killed on remote-host 2026-12-03): run it alone on an idle host.
import os, sys, subprocess, tempfile
S = os.path.expanduser('~/c2x-diff/c4x_sxfac976108/base.rvt')
if not os.path.exists(S):
    print('skip: sample absent'); sys.exit(0)
here = os.path.dirname(os.path.abspath(__file__))
d = tempfile.mkdtemp(dir=os.path.expanduser('~/c3x-tmp-c4x'))
o = os.path.join(d, 'o.rvt')
r = subprocess.run([sys.executable, '-c', 'import sys; sys.path.insert(0,%r); from rvtballet.cli import main; main(sys.argv[1:])' % os.path.join(here, '..'),
                    'edit', S, '--move', '976108', '1', '0', '0', '-o', o], capture_output=True, text=True, env=dict(os.environ, RVTPLAT_MEM_GB=os.environ.get('RVTPLAT_MEM_GB', '4'), RVTBALLET_EDIT_BACKEND='rvtedit'))
assert os.path.exists(o), r.stdout + r.stderr
r2 = subprocess.run([sys.executable, os.path.join(here, '..', 'tools', 'rvt_diff.py'), S, o, '--ids', '976108', '--max', '20'], capture_output=True, text=True)
assert 'GLine.m_origin' in r2.stdout, 'GLine.m_origin not moved:\n' + r2.stdout[-800:]
assert 'FamilyInstance.m_instOrigin' not in r2.stdout, 'zero m_instOrigin of a line-based instance must stay (Revit leaves it):\n' + r2.stdout[-800:]
print('line-based instance move ok')
