"""c7x-opusmoves item 62: move/rotate of an element that belongs to a design option (Element.m_designOptionId is a real id) is refused at the edit layer.
Revit edits option elements only inside that option's edit mode; before this the in-place SAVE refused (save.membership) but SAVE AS and apply_full
callers accepted the move. No Autodesk sample holds design options (j108 scan), so the option id is simulated (edit._field64 patched for the target)
on a move that is otherwise accepted (column 301595 of the synthetic write-lab scene 2024_writer_cols2.rte, built on the Autodesk 2024 template; same base as test_save_crash_move). The unpatched move stays accepted; the source file is untouched."""
import os, sys, tempfile, shutil, hashlib, glob
os.environ.setdefault("RVTBALLET_ROOMBOUND_WITH_ROOMS", "1")  # c2x-rvtdiff 117: this test guards something other than the room rule; the rule (q91) refuses the cols2 column move at setup otherwise
import atexit as _ax, shutil as _sh; _T = tempfile.mkdtemp(); _ax.register(_sh.rmtree, _T, True); os.environ.update(SAVEGATE_JOURNAL=_T + '/j', SAVEGATE_CACHE=_T + '/c', RVTBALLET_SNAPSHOT_CACHE=_T + '/snap', RVTBALLET_EDIT_BACKEND='rvtedit', RVT_CORE_NOCACHE='1')
os.environ.pop('RVTBALLET_MOVE_ANY', None)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtballet import save, edit
g = glob.glob(os.path.expanduser('~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte'))
if not g or not save.SaveSessions().available: print('skip'); sys.exit(0)
src = os.path.join(_T, 'src.rte'); shutil.copy(g[0], src); h0 = hashlib.sha256(open(src, 'rb').read()).hexdigest()
d = save.SaveSessions().doc('m', src)
E = int(os.environ.get('DOPT_EID', '301595'))
OPS = [{'op': 'move', 'eid': E, 'dx': 1.0, 'dy': 0.0, 'dz': 0.0}, {'op': 'rotate', 'eid': E, 'deg': 30.0}]
f0 = edit._field64
edit._field64 = lambda ed, eid, name: 4242 if int(eid) == E and name == 'Element.m_designOptionId' else f0(ed, eid, name)
try:
    for op in OPS:
        try: edit.apply_full(d.buf, [edit.validate_op(dict(op))]); raise SystemExit('ESCAPE: %s of design-option element %d accepted' % (op['op'], E))
        except edit.EditError as x: assert 'design option 4242' in str(x) and str(E) in str(x), str(x)[:200]
finally: edit._field64 = f0
nb, _ = edit.apply_full(d.buf, [edit.validate_op(dict(OPS[0]))])      # control: same move, no option -> accepted
assert nb != d.buf
assert hashlib.sha256(open(src, 'rb').read()).hexdigest() == h0
print('design-option move/rotate refused, plain move accepted OK')
