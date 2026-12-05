"""c5x-opusupgrade 2026-11-30: rvtw.last_shape_ok / min_last_page follow Revit's least-parity last ECC page size.
Revit 2023 VM verdicts (same partition, single variable): 5030 FAIL, 5047 PASS; the other values are VM-judged sizes."""
import os, sys
sys.path[:0] = [os.path.join(os.path.dirname(__file__), '..', 'write-lab')]
import rvtw, ecc

def _brute():
    out = set(); A = sorted(ecc.ALLOWED)
    for bits in range(0, 8 * rvtw.PAGE_PAYLOAD + 1, 1):
        best = None
        for d in A:
            Lmax = (1 << d) - 1; u = -(-bits // (Lmax - d))
            if u > 65: u += u % 2 == 0; L = Lmax
            else:
                u = 65; L = d + (-(-bits // 65))
                if L > Lmax: continue
            if u > 255: continue
            if best is None or d * u < best[0]: best = (d * u, d, u, L)
        if best and best[2] == 65: out.add(-(-65 * best[3] // 8))
    return out

def test_fast_table_equals_brute_force():
    assert rvtw._revit_u65_sizes() == _brute()

def test_vm_verdicts():
    for N in (7654, 8654, 1601, 10977, 13764, 59619, 5047, 25): assert rvtw.last_shape_ok(N), N
    for N in (5030, 8652, 6856, 13654, 6848, 5027): assert not rvtw.last_shape_ok(N), N

def test_min_last_page_is_revit_choice():
    assert rvtw.min_last_page(4940) == 5047
    for r in range(1, rvtw.PAGE_PAYLOAD, 97):
        N = rvtw.min_last_page(r); assert rvtw.last_shape_ok(N) and ecc.data_capacity(N) >= r
