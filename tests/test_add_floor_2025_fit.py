"""c4x-opusadds 2026-11-29: floor ADD on the Autodesk Snowdon Structural 2025 sample. With the 2024 fit the generator wrote the floor's bbox
doubles at header bytes 88-127, over Revit 2025's id slots (2025 has them at 264-296): Revit silently dropped 5 of 8 new elements (VM flp).
The product tool must use the 2025 fit (files/floorfit_2025.json from a Revit floors12 witness), keep Revit's header bytes there, and write
the target partition's creation-episode rows (span-arrow f2 = 0xffffffff, as Revit). Needs the Autodesk sample + a local Revit witness."""
import os, struct, subprocess, sys, tempfile, hashlib
import pytest
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); T = os.path.join(H, 'tools', 'rvt_add_floor_gen.py')
S = os.path.expanduser('~/rvt-research/corpus/2025/49_Snowdon_Towers_Sample_Structural.rvt')
X = os.path.expanduser('~/c2x-opusadds-work/fl25/wit/floor.rvt')

@pytest.mark.skipif(not (os.path.exists(S) and os.path.exists(X)), reason='Autodesk 2025 sample or local Revit witness absent')
def test_floor_add_2025_fit_and_rows():
    sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab')]
    import rvtgen
    d = tempfile.mkdtemp(); o = os.path.join(d, 'f.rvt'); h = hashlib.sha256(open(S, 'rb').read()).hexdigest()
    r = subprocess.run([sys.executable, T, S, X, o, '0', '0', '10', '10'], capture_output=True, text=True, timeout=3000)
    assert r.returncode == 0 and os.path.exists(o), r.stderr[-400:]
    assert hashlib.sha256(open(S, 'rb').read()).hexdigest() == h
    g = rvtgen.Gen(o); et = g._et(); n = struct.unpack_from('<I', et, 2)[0]
    rows = {struct.unpack_from('<Q', et, 6 + 40 * k)[0]: struct.unpack_from('<3I', et, 6 + 40 * k + 8) for k in range(n)}
    new = list(range(1032722, 1032730))
    assert [rows[i] for i in new] == [(1056, 1056, 1056)] * 7 + [(1056, 1056, 0xffffffff)], [rows.get(i) for i in new]
    ho = bytes(rvtgen.Gen(o, part='Partitions/22').template(1032724)['hdr']); hx = bytes(rvtgen.Gen(X, part=rvtgen.row_partitions(X)[1][1032724]).template(1032724)['hdr'])
    assert len(ho) == len(hx) == 453 and ho[88:128] == hx[88:128], (ho[88:128].hex(), hx[88:128].hex())
