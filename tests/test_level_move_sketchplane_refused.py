"""Severity-1 regression (c2x-rvtmove 2026-12-04): synthetic 2024 house3 Level 2607 (two SketchPlanes name it via m_datumPlaneId, their sketch curves sit at its elevation): the Revit VM twin rewrites VarSketch 301992 and CurveElem 301995 that a writer-only level move left unchanged (judge1 FAIL 'Revit-made twin also changes 2 element(s)'). The move must now be refused at edit time.
Levels 5855/5877/5913 have no such plane and stay accepted (judge1 PASS). Run: python tests/test_level_move_sketchplane_refused.py"""
import os, sys
S = os.path.expanduser('~/rvt-research/write-lab/scenes/2024_house3.rte')
if not os.path.exists(S): print('skipped'); sys.exit(0)
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; os.environ['RVT_CORE_NOCACHE'] = '1'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import rvtballet.edit as E
sys.path.insert(0, E.WL); sys.path.insert(0, os.path.expanduser('~/rvt-research'))
class _Ed:
    def __init__(self, src): self.src = src
def test_placed_on_level():
    ed = _Ed(S)
    assert E._placed_on_level(ed, 2607), 'level 2607 must count its SketchPlanes as placed on it'
    for lv in (5855, 5877, 5913): assert not E._placed_on_level(ed, lv), (lv, E._placed_on_level(ed, lv))
    print('2607 ->', E._placed_on_level(ed, 2607)[:6], '| 5855 ->', len(E._placed_on_level(ed, 5855)))
if __name__ == '__main__': test_placed_on_level()

def test_gate_found_instance_refs():
    """levels the save gate refused with 422 (differences outside the declared edit = FamilyInstance constraint refs) are now refused by the edit rule too; judge1-PASS levels stay free"""
    sc = os.path.expanduser('~/rvt-research/write-lab/scenes/')
    for f, bad, ok in (('2024_writer_campus3.rte', (2607, 301597), (5855,)), ('2024_writer_house2.rte', (301604,), (301632, 5855)), ('2024_writer_office6.rte', (301606,), (5855,))):
        if not os.path.exists(sc + f): continue
        ed = _Ed(sc + f)
        for lv in bad: assert E._placed_on_level(ed, lv), (f, lv)
        for lv in ok: assert not E._placed_on_level(ed, lv), (f, lv)
    print('instance-ref levels OK')
if __name__ == '__main__': test_gate_found_instance_refs()
