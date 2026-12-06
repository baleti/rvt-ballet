"""# RVT_TEST_TIMEOUT=3600. c7x-opusmoves queue 155: the default roof co-move (2024-2026) is witnessed ONLY for a sloped-glazing curtain
panel hosted by the roof (all Revit twins 2021-2026: category Curtain Panels, record carries CurtainCellFamRef fields). A skylight or any
other insert CUTS the roof (opening geometry Revit recomputes) and was accepted by the old rule (ProfileRoof + exactly one hosted
FamilyInstance). The hosted instance's CurtainCellFamRef fields are SIMULATED away (its trace without them = a non-curtain insert); the
move must then be refused with the 'hosts elements' reason. Control: the unmodified default co-move is accepted. Local Revit-made base
(glazing roof on an Autodesk 2024 template); skips when absent."""
import os, sys, hashlib
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVT_CORE_NOCACHE='1')
for k in ('RVTBALLET_ROOF_COMOVE', 'RVTBALLET_MOVE_ANY'): os.environ.pop(k, None)
from rvtballet import edit
B = os.path.expanduser('~/c2x-diff/c2rfy24/after.rte')
ROOF, INST = 743455, 743470
if not os.path.isfile(B): print('skip'); sys.exit(0)
buf = open(B, 'rb').read(); h = hashlib.sha256(buf).hexdigest()


def run():
    try: edit.apply_full(buf, [edit.validate_op({'op': 'move', 'eid': ROOF, 'dx': 1.0})]); r = None
    except (edit.EditError, NotImplementedError) as x: r = str(x)
    assert hashlib.sha256(buf).hexdigest() == h, 'source changed'
    return r


r = run(); assert r is None, 'control: default roof co-move no longer accepted: %r' % r; print('OK control accepted')
a0 = edit.apply_full


def no_curtain(b, ops, *a, **k):      # wrap trace on the document the edit builds: drop the panel's CurtainCellFamRef lines
    import rvtballet.edit as E
    orig_move_roof = E._move_roof
    def mr(ed, o):
        t0 = ed.g.e.trace
        def tr(e, *aa, **kk):
            t = t0(e, *aa, **kk)
            return (t[0], t[1], t[2], [l for l in t[3] if not str(l[1]).startswith('CurtainCellFamRef.')]) + tuple(t[4:]) if e == INST else t
        ed.g.e.trace = tr
        try: return orig_move_roof(ed, o)
        finally: ed.g.e.trace = t0
    E._move_roof = mr
    try: return a0(b, ops, *a, **k)
    finally: E._move_roof = orig_move_roof


edit.apply_full = no_curtain
try: r = run()
finally: edit.apply_full = a0
assert r and 'hosts elements' in r and str(ROOF) in r, 'ESCAPE: roof with a non-curtain hosted insert co-moved: %r' % r
print('OK non-curtain insert refused:', r[:120]); print('pass')
