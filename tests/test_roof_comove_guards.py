"""c7x-opusmoves 2026-11-29 (queue 55): the opt-in roof + hosted instance co-move (RVTBALLET_ROOF_COMOVE=1) is witnessed only for a FREE hosted
instance (Revit twins c7rfmv2021/2022/2023). A pinned hosted instance, or one referenced by another element (tag, dimension), must be refused
with nothing written; before the _comove_guard fix both were silently co-moved. The pinned / referenced states are simulated on the Revit-made
2023 base (the real Revit-pinned base comes from twin c7rfpin2023). Skips when the local twin dir is absent."""
import os, sys, glob
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_SKETCHMOVE_4B='1', RVTBALLET_ROOF_COMOVE='1', RVT_CORE_NOCACHE='1'); os.environ.pop('RVTBALLET_MOVE_ANY', None)
from rvtballet import edit

S = glob.glob(os.path.expanduser('~/c2x-diff/c7rfmv2023/base.*'))
ROOF, INST = 300539, 300554


def _run():
    return edit.apply_full(open(S[0], 'rb').read(), [edit.validate_op({'op': 'move', 'eid': ROOF, 'dx': 1.0, 'dy': 0.0, 'dz': 0.0})])


def main():
    if not S: print('skip: no c7rfmv2023 twin'); return
    out, _ = _run(); assert out, 'free hosted instance co-move must still be accepted'
    pin0 = edit._is_pinned
    edit._is_pinned = lambda ed, e: e == INST or pin0(ed, e)
    try:
        try: _run(); raise AssertionError('pinned hosted instance was co-moved (ESCAPE)')
        except edit.EditError as x: assert 'pinned' in str(x) and str(INST) in str(x), x
    finally: edit._is_pinned = pin0
    import rvtedit      # importable once edit has run (it sets the path)
    dep0 = rvtedit.Edit.dependents
    rvtedit.Edit.dependents = lambda self, e, *a, **k: (list(dep0(self, e, *a, **k)) + [999999]) if e == INST else dep0(self, e, *a, **k)
    try:
        try: _run(); raise AssertionError('referenced hosted instance was co-moved (ESCAPE)')
        except edit.EditError as x: assert 'referenced by' in str(x) and str(INST) in str(x), x
    finally: rvtedit.Edit.dependents = dep0
    print('roof co-move guards: free accepted, pinned + referenced hosted instance refused')


def test_roof_comove_guards(): main()


if __name__ == '__main__': main()
