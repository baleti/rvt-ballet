"""# RVT_TEST_TIMEOUT=2400. Save gate: a delete output in which a SURVIVING element still names a removed element in its header parent lists
(ElementParents m_deletion / m_regenOnly / m_appearanceParents) must be refused by save._readback. Revit deletes such a survivor when it opens the
file (c3x-opusjudge VM proof, Revit 2021: Autodesk rme_basic 2021 wall 573386 deleted alone, its LinearDimStrings 585317/585318 vanish on open),
so the file opens clean while more is gone than the user deleted. Before c7x-opusmoves 2026-11-23 the gate checked record-field references only.
Fails without the check (no header-parent refusal), passes with it. Autodesk sample; skip when absent."""
import os, sys, subprocess, tempfile
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, R)
S = os.path.expanduser('~/rvt-research/corpus/2021/28_rme_basic_sample_project.rvt')
LAB = os.path.expanduser('~/rvt-research/edit-lab/rvtedit.py')
if not (os.path.exists(S) and os.path.exists(LAB)): print('skip'); sys.exit(0)
os.environ.pop('RVTBALLET_SURVIVOR_PARENTS', None)
from rvtballet import save
o = tempfile.mktemp(suffix='.rvt', prefix='survgate-')
env = dict(os.environ); env.pop('RVTEDIT_DAMAGED_FORCE', None)
r = subprocess.run([sys.executable, LAB, S, o, 'del:573386'], capture_output=True, text=True, env=env, timeout=1800)
assert os.path.exists(o), r.stderr[-500:]
try:
    src, nb = open(S, 'rb').read(), open(o, 'rb').read()
    sp = save.survivor_parents(src, nb)
    assert {s for s, _, d in sp if d == 573386} >= {585317, 585318}, sp
    msgs = []
    try: save._readback(src, nb, [{'op': 'delete', 'eid': 573386}])
    except Exception as e: msgs = [str(e)] + [str(x) for x in (e.args[1].get('unexpected', []) if len(e.args) > 1 and isinstance(e.args[1], dict) else [])]
    assert any('header parent list' in m for m in msgs), msgs[:3]
    print('PASS survivor header-parent gate:', len(sp), 'hits; refused:', [m for m in msgs if 'header parent' in m][0][:160])
finally:
    try: os.remove(o)
    except OSError: pass
