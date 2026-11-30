"""c5x-opusupgrade 2026-11-30: a paged stream whose last ECC page has a shape Revit never writes (ecc.params(N) = (d, u, L) with u != 65 and
not (odd u > 65 and L == 2**d - 1)) is refused by source_damage, even when every page passes ECC. Revit 2023 rejected such files
(CorruptModel) in 7 of 7 single-variable VM trials; Revit-written files never contain one (988 of 988 last pages).
Autodesk sample rst_basic (Revit 2023 save) from the local corpus; skipped when absent."""
import os, sys, glob, pytest
sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
from savegate import adapters
import cfb, rvtw, ecc
F = (glob.glob(os.path.expanduser('~/rvt-research/corpus/2023/*rst_basic_sample_project.rvt')) or [''])[0]
pytestmark = pytest.mark.skipif(not os.path.exists(F), reason='no rst_basic 2023 sample')

def test_shape_rule_values():
    # accepted: sizes that PASSed in the Revit 2023 VM, plus 5047 = Revit's own choice where we had written 5030
    for N in (7654, 8654, 1601, 10977, 13764, 59619, 5047): assert adapters._ecc_last_shape_ok(N), N
    # refused: sizes that FAILed (5030 = (11,65,619) looks like a valid shape, but Revit writes 5047 (9,79,511) for that data)
    for N in (8652, 6856, 13654, 6848, 5027, 5030): assert not adapters._ecc_last_shape_ok(N), (N, ecc.params(N))

def _rebuild_last(N_of):
    b = open(F, 'rb').read(); c = cfb.CFB(b)
    names = [n for n in c.streams() if n.startswith('Partitions/')]
    n = max(names, key=lambda k: len(c.streams()[k].data))
    st = rvtw.Stream(bytes(c.streams()[n].data)); tail = len(st.payload) % rvtw.PAGE_PAYLOAD
    N = N_of(st, tail)
    c.streams()[n].data = st.build(st.payload, N_last=N, keep_spare=False)
    return n, N, c

def _first_invalid(st, tail):
    N = max(tail + 8, 137)
    while not (ecc.params(N) and ecc.data_capacity(N) >= tail and not adapters._ecc_last_shape_ok(N)): N += 1
    return N

def test_clean_sample_not_flagged():
    assert not any('shape Revit never writes' in e for e in adapters.RvtAdapter().source_damage(open(F, 'rb').read()))

def test_same_page_size_not_flagged(tmp_path):
    n, N, c = _rebuild_last(lambda st, tail: st.N_last)
    assert adapters._ecc_last_shape_ok(N)
    p = str(tmp_path / 'same.rvt'); cfb.write(c, p)
    assert not any('shape Revit never writes' in e for e in adapters.RvtAdapter().source_damage(open(p, 'rb').read()))

def test_invalid_last_page_shape_flagged(tmp_path):
    n, N, c = _rebuild_last(_first_invalid)
    p = str(tmp_path / 'bad.rvt'); cfb.write(c, p)
    errs = adapters.RvtAdapter().source_damage(open(p, 'rb').read())
    assert not any('ECC bad' in e for e in errs), errs           # every page is valid ECC: only the shape rule catches it
    assert any(e.startswith(n) and 'shape Revit never writes' in e for e in errs), errs

def test_shape_rule_values_2024_2026():
    # c5x-opusupgrade 2026-11-30 j23/j25 (Revit 2024/2025/2026 VM, full readback, single variable: only the last page size differs)
    # PASS: Revit's own sizes (Snowdon Site 61155/60131/8385) and Revit's least-parity 3762 (9,65,463) on HVAC 2024/2025/2026
    for N in (61155, 60131, 8385, 3762): assert adapters._ecc_last_shape_ok(N), N
    # FAIL CorruptModel: 61166 (11,242,2022) 2024, 8390 (11,68,987) 2026, 4160 (11,65,512) u==65 non-least-parity on 2024/2025/2026
    for N in (61166, 8390, 4160): assert not adapters._ecc_last_shape_ok(N), (N, ecc.params(N))

@pytest.mark.xfail(strict=True, reason='KNOWN ESCAPE (c5x-opusupgrade 2026-11-30): Revit 2025 crashes on DocumentIncrementTable last page 1341 (9,65,165) '
                   'where it writes 1350 (7,85,127) for the same data; the size-only rule accepts 1341. See NEEDS-FROM-SAVEGATE.md')
def test_known_escape_1341():
    assert not adapters._ecc_last_shape_ok(1341) and not adapters._ecc_last_shape_ok(1349)      # j31: 1349 (9,65,166) crashes Revit 2025 too; 1430 (9,65,176) and 1350 (7,85,127) PASS
