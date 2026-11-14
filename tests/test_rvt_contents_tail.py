"""Contents stream grown by 16 zero bytes (declared size beyond the data): Revit 2020 refuses it, the gate must flag it (c7x-fam2020, Autodesk sample 2026 template)."""
import os, pytest, olefile
from savegate import adapters
F = os.path.expanduser('~/rvt-research/corpus/2026/77_Construction-DefaultMetric.rte')

@pytest.mark.skipif(not os.path.exists(F), reason='no corpus sample')
def test_contents_tail_grown_flagged():
    c = olefile.OleFileIO(F).openstream('Contents').read()
    assert adapters._rvt_contents_damage(c) == []
    assert any('after the gzip block' in e for e in adapters._rvt_contents_damage(c + b'\0' * 16))

D5 = os.path.expanduser('~/c7x-pout/s116/D5_2020.rvt')

@pytest.mark.skipif(not os.path.exists(D5), reason='no local regression file')
def test_revit_refused_size_plus16_file_flagged():
    assert any('after the gzip block' in e for e in adapters._rvt_contents_damage(olefile.OleFileIO(D5).openstream('Contents').read()))
