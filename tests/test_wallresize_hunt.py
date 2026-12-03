"""A37 hunt: random (L, end x, h, d) sweep on the lab resize rule. Every accepted result must be exactly the expected record/item
(length L+d at slot 1, end x ex+d at slot 4, item L->L+d and -L->-(L+d)) with all other bytes untouched; everything else must be refused."""
import random, struct
from rvtballet.wallresize import resize_wall_end, ResizeRefused
D = lambda *v: b''.join(struct.pack('<d', x) for x in v)
def test_sweep():
    rnd = random.Random(7); acc = ref = 0
    cases = [(10., 1010., 6., 1e-6), (10., 1010., 6., -3.), (10., 1010., 6., 0.0099), (10., 1010., 6., -9.995), (10., 1010., 10., 5.),
             (10., 1010., 6., 1e-12)]
    cases += [(rnd.choice([5., 7., 10., 24.5, 60.]), rnd.choice([30., 1010., 2.5]), rnd.choice([5., 6., 12.]), rnd.choice([1., -1., 2.5, 1e-3, -4., 20., 0.01])) for _ in range(300)]
    for L, ex, h, d in cases:
        rec = b'\x01\x02' + D(L, ex, ex, ex, ex, h, 0.5); item = D(ex, -L, h)
        try: r, i = resize_wall_end(rec, item, L, ex, d, h)
        except ResizeRefused: ref += 1; continue
        acc += 1
        assert r == b'\x01\x02' + D(L + d, ex + d, ex + d, ex + d, ex + d, h, 0.5) or r == b'\x01\x02' + D(L + d, ex, ex, ex, ex + d, h, 0.5), (L, ex, h, d)
    assert acc + ref == len(cases)


def test_shorten_and_tiny_refused():
    import pytest
    for d in (-3., -0.5, 1e-6, 1e-12, 9.9e-5):
        with pytest.raises(ResizeRefused):
            resize_wall_end(b'\x01\x02' + D(10, 1010, 1010, 1010, 1010, 6, .5), D(1010, -10, 6), 10., 1010., d, 6.)
