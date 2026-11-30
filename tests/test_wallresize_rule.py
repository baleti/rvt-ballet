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
