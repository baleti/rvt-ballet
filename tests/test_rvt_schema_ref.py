"""c6x-rvtread queue 83: opt-in SAVEGATE_RVT_SCHEMA_REF: a damaged identifier in Formats/Latest (1 flipped bit, accepted by the structural parse) is reported. Autodesk sample from the local corpus."""
import os, sys, zlib, shutil, glob, pytest
sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
from savegate import adapters
import cfb, rvtw
F = os.path.expanduser('~/rvt-research/corpus/2024/71_Construction-DefaultMetric.rte')
@pytest.mark.skipif(not os.path.exists(F), reason='no corpus sample')
def test_schema_identifier_flip(tmp_path, monkeypatch):
    others = [f for f in glob.glob(os.path.expanduser('~/rvt-research/corpus/2024/*.r*')) if f != F and os.path.getsize(f) < 20e6 and f.endswith('.rte')][:2]
    if not others: pytest.skip('no reference files')
    for f in others: shutil.copy(f, tmp_path)
    monkeypatch.setenv('SAVEGATE_RVT_SCHEMA_REF', str(tmp_path))
    b = open(F, 'rb').read(); a = adapters.RvtAdapter()
    assert a.source_damage(b) == []
    # flip a letter of the identifier m_orderedViewSheetList inside the INFLATED schema and re-deflate: same structure, damaged name
    S = cfb.CFB(b).streams()['Formats/Latest'].data; P = rvtw.Stream(S).payload; i = P.find(rvtw.GZ)
    raw = zlib.decompressobj(-15).decompress(P[i + 10:]); k = raw.find(b'm_orderedViewSheetList'); assert k > 0
    bad = raw[:k + 2] + b'P' + raw[k + 3:]
    ids = adapters._schema_unknown_identifiers(bad, str(tmp_path), b)
    assert 'm_PrderedViewSheetList' in ids
    assert adapters._schema_unknown_identifiers(raw, str(tmp_path), b) == set()      # the clean schema is fully known
