"""A68 (c2x-rvtmove 2026-12-04): synthetic 2024 writer_grids1: columns 301563/301564 carry m_attachToGrid [1,1] (no EID naming the grid); the save gate refused a perpendicular grid move because of them. The edit rule must now see them. Run: python tests/test_grid_move_attached_instance_refused.py"""
import os, sys
S = os.path.expanduser('~/rvt-research/write-lab/scenes/2024_writer_grids1_2024.rte')
if not os.path.exists(S): print('skipped'); sys.exit(0)
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; os.environ['RVT_CORE_NOCACHE'] = '1'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import rvtballet.edit as E
sys.path.insert(0, E.WL); sys.path.insert(0, os.path.expanduser('~/rvt-research'))
class _Ed: src = S
def test_attached():
    got = {i for i, _ in E._grid_attached_instances(_Ed)}
    assert {301563, 301564} <= got, got
    print('attached instances', sorted(got))
if __name__ == '__main__': test_attached()
