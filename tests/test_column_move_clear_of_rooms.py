"""c1x-rvtmove 2026-12-05: a column move is accepted in a file with rooms only when the column's old AND new XY box are >= 1 ft clear of every room box (synthetic 2024 write-lab cols2: room 301587 spans x 0.57..19.77; column 301598 at x 25.5 is clear, 301592 at x 9.5 is inside). Fails without edit._column_clear_of_rooms (every column move refused). Run: python tests/test_column_move_clear_of_rooms.py"""
import os, sys
S = os.path.expanduser('~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte')
if not os.path.exists(S): print('skipped'); sys.exit(0)
os.environ['RVT_CORE_NOCACHE'] = '1'; os.environ['RVTBALLET_COLUMN_CLEAR_OF_ROOMS'] = '1'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import rvtballet.edit as E
class _Ed: src = S
def mv(eid, dx, dy=0.0): return {'op': 'move', 'eid': eid, 'dx': dx, 'dy': dy, 'dz': 0.0}
def test_clear():
    assert E._column_clear_of_rooms(_Ed, mv(301598, 1.0))          # far outside the room, stays outside
    assert not E._column_clear_of_rooms(_Ed, mv(301592, 1.0))      # inside the room
    assert not E._column_clear_of_rooms(_Ed, mv(301598, -10.0))    # lands within 1 ft of the room box
    assert not E._column_clear_of_rooms(_Ed, mv(301598, -5.0))     # lands 0.7 ft from the room box (margin)
    assert E._column_clear_of_rooms(_Ed, {'op': 'rotate', 'eid': 301598, 'deg': 30.0})       # rotate: far from the room even grown by its diagonal
    assert not E._column_clear_of_rooms(_Ed, {'op': 'rotate', 'eid': 301592, 'deg': 30.0})   # inside the room
    assert not E._column_clear_of_rooms(_Ed, mv(999999999, 1.0))   # unknown id: refuse
    print('ok')

def test_default_off():
    os.environ.pop('RVTBALLET_COLUMN_CLEAR_OF_ROOMS'); assert not E._column_clear_of_rooms(_Ed, mv(301598, 1.0)); os.environ['RVTBALLET_COLUMN_CLEAR_OF_ROOMS'] = '1'
if __name__ == '__main__': test_clear(); test_default_off(); print('ok2')
