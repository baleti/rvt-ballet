"""c5x-opusupgrade item 100: a .rvt carrying a stream Revit never writes (third-party data) used to be refused as 'already damaged ...
fail their checksum' although Revit 2024 opens it cleanly (VM). It stays REFUSED (saving such a file is not verified), but the reason now
names the foreign stream instead of claiming damage. Damage in a real Revit stream keeps its damage label. Local Autodesk sample (skips without it)."""
import os, sys, types
import pytest
H = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, H)
WL = os.path.expanduser('~/rvt-research/write-lab')
S = os.path.expanduser('~/rvt-research/corpus/2025/74_Construction-DefaultMetric.rte')
if not (os.path.exists(S) and os.path.isdir(WL)): pytest.skip('local Autodesk sample / write-lab absent', allow_module_level=True)
sys.path.insert(0, WL)
import cfb
from rvtballet import save


def _with_streams(tmp_path):
    c = cfb.CFB(open(S, 'rb').read())
    cfb.add_stream(c, 0, 'ZZ3rdPartyData', bytes(range(256)) * 64); cfb.add_stream(c, 0, 'tiny', b'hello unknown ministream')
    p = str(tmp_path / 'unk.rte'); cfb.write(c, p); return open(p, 'rb').read()


def test_clean_sample_has_no_damage():
    assert save.source_damage(open(S, 'rb').read()) == []


def test_foreign_stream_refused_with_its_own_reason(tmp_path):
    buf = _with_streams(tmp_path)
    bad = save.source_damage(buf)
    assert bad and all(k.endswith(' (not a Revit stream)') for k, _ in bad)
    assert {k.split(' (')[0] for k, _ in bad} == {'ZZ3rdPartyData', 'tiny'}
    with pytest.raises(save.SourceDamaged) as e: save._refuse_damaged(types.SimpleNamespace(buf=buf))
    m = str(e.value)
    assert 'does not write' in m and 'ZZ3rdPartyData' in m and 'damaged' not in m and 'Nothing was written' in m


def test_real_stream_damage_keeps_damage_label(tmp_path):
    c = cfb.CFB(open(S, 'rb').read()); st = c.streams()['Global/History']
    d = bytearray(st.data); d[len(d) // 2] ^= 0x10; st.data = bytes(d)
    p = str(tmp_path / 'flip.rte'); cfb.write(c, p); buf = open(p, 'rb').read()
    bad = save.source_damage(buf)
    assert bad and not any('not a Revit stream' in k for k, _ in bad)
    with pytest.raises(save.SourceDamaged, match='already damaged'): save._refuse_damaged(types.SimpleNamespace(buf=buf))
