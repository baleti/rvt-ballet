import struct, pytest
from rvtballet.wallresize import resize_wall_end, ResizeRefused, REC_SUBS
D = lambda *v: b''.join(struct.pack('<d', x) for x in v)
def rec(L=10., ex=1010., h=6.):
    # REC_SUBS occurrences: 1 length, 0 neg, 4 end x
    return b'\x01\x02' + D(L, ex, ex, ex, ex, h, 0.5)
def test_ok():
    r, i = resize_wall_end(rec(), D(1010., -10., 6.), 10., 1010., 3., 6.)
    assert r == rec(13., 1013.) and i == D(1013., -13., 6.)
def test_height_equals_length_refused():
    with pytest.raises(ResizeRefused):
        resize_wall_end(rec(h=10.), D(10.), 10., 1010., 2., 10.)
def test_bad_layout_refused():
    with pytest.raises(ResizeRefused):
        resize_wall_end(b'\0' * 40, b'', 10., 1010., 2., 6.)
@pytest.mark.parametrize('v', [float('nan'), float('inf'), 0.0, -20.0])
def test_hostile_delta(v):
    with pytest.raises(ResizeRefused):
        resize_wall_end(rec(), b'', 10., 1010., v, 6.)


def test_new_length_equal_old_end_x_refused():
    """severity-1 hunt 2026-12-03: L=10, end x=30, d=+20 gave [50,50,50,-30,50] (the written 30 was replaced again by the end-x rule)"""
    import struct
    import pytest
    from rvtballet.wallresize import resize_wall_end, ResizeRefused
    d = lambda *v: b''.join(struct.pack('<d', x) for x in v)
    with pytest.raises(ResizeRefused):
        resize_wall_end(d(10, 10, 10, -10, 30), d(10, 30), 10.0, 30.0, 20.0, 6.0)
    with pytest.raises(ResizeRefused):
        resize_wall_end(d(10, 10, 10, -10, 30), d(10, 30), 10.0, 30.0, -9.999999999, 6.0)
