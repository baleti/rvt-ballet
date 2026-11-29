"""RVT_RTF_IRESPACE: rtf_text and rtf_styled must agree on the italic re-on delimiter space, else the styled runs are dropped (synthetic RTF)"""
from rvtsheets import gfx

R = r'{\rtf1{\fonttbl{\f0 Arial;}}\pard\i\f0\fs25\par \pard\i0 Community Planning\i :\par Next\par}'
R1 = r'{\rtf1{\fonttbl{\f0 Arial;}}\pard\f0\fs38 Community Planning\i :\par}'


def _joined(raw):
    return [''.join(t for t, b, i in ln) for ln in gfx.rtf_styled(raw)]


def test_text_and_runs_agree():
    for raw in (R, R1):
        assert [l for l in gfx.rtf_text(raw).split('\n') if l] == [l for l in _joined(raw) if l]


def test_respace_only_after_i0():
    assert 'Planning :' in gfx.rtf_text(R)
    assert 'Planning:' in gfx.rtf_text(R1)
