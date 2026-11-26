import numpy as np
from rvtsheets.gridhead import level_head_ends

L = np.array([-39.6, -19.7]); R = np.array([60.0, -19.7])


def pts(ends):
    return [tuple(np.round(p, 3)) for p, _ in ends]


def test_default_right_head():
    assert pts(level_head_ends(L, R, None)) == [tuple(R)]
    assert pts(level_head_ends(L, R, 48)) == [tuple(R)]


def test_bit3_hides_default_head():
    assert level_head_ends(L, R, 8) == []


def test_bits_9_left_only():
    e = level_head_ends(L, R, 9)
    assert pts(e) == [tuple(L)] and e[0][1][0] < 0      # direction points outward (left)


def test_bit0_adds_left_head():
    assert pts(level_head_ends(L, R, 1)) == [tuple(R), tuple(L)]


def test_switch_off_keeps_old_rule():
    assert pts(level_head_ends(L, R, 9, use_bits=False)) == [tuple(R)]


def test_section_level_without_extent_heads_right(monkeypatch):
    from rvtsheets.gridhead import order_ends
    a, b = np.array([-3.49, 12.47]), np.array([-28.92, 12.47])      # E101 Power Riser - East, Level 2 (uv1 left)
    o0, o1 = order_ends(a, b, 'Level', 'section', False, False, True, 0.0)
    assert o1[0] > o0[0]
    o0, o1 = order_ends(a, b, 'Level', 'section', False, True, True, 0.0)      # stored per-view extent: untouched
    assert o1[0] < o0[0]
    monkeypatch.setenv('RVT_LEVEL_RIGHT_DEFAULT', '0')
    o0, o1 = order_ends(a, b, 'Level', 'section', False, False, True, 0.0)
    assert o1[0] < o0[0]
