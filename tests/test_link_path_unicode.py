"""c2x-rvtquery 2026-11-19: set_link_path to a unicode path (umlaut, CJK, astral emoji) on the public HVAC 2024 sample (RVT_LINK_SAMPLE, link symbol 1363937).
Offline: only the symbol record may change (elements diff), the path must read back exactly (UTF-16 round trip), no other element touched. NOT a Revit VM verdict."""
import os, struct, sys, pytest
F = os.path.expanduser(os.environ.get('RVT_LINK_SAMPLE', '~/c3x-tmp/cy/ctl_42_Snowdon_Towers_Sample_HVAC.rvt')); E = 1363937
pytestmark = pytest.mark.skipif(not os.path.exists(F), reason='no sample')
PATHS = ['Gebäude_Ünïcöde.rvt', '建築_構造.rvt', 'Sub\\\U0001F3D7_struct.rvt']

@pytest.mark.parametrize('val', PATHS)
def test_unicode_link_path(monkeypatch, val):
    monkeypatch.setenv('RVTBALLET_ENABLE_LINKPATH', '1'); monkeypatch.setenv('RVTBALLET_EDIT_BACKEND', 'rvtedit')
    for p in (os.path.expanduser('~/rvt-research/edit-lab'), os.path.expanduser('~/rvt-research'), os.path.expanduser('~/src/savegate'), os.path.expanduser('~/src/rvt-extract')): sys.path.insert(0, p)
    from rvtballet import edit
    import rvtedit
    from savegate import rvt_elements as R
    buf = open(F, 'rb').read()
    out = bytes(edit.apply(buf, [{'op': 'set_link_path', 'eid': E, 'value': val}]))
    a, b = R.elements(buf), R.elements(out)
    assert set(a) == set(b), 'element set changed'
    assert [k for k in a if a[k] != b[k]] == [E], 'unexpected changed elements: %s' % [k for k in a if a[k] != b[k]][:5]
    ed = rvtedit.Edit.__new__(rvtedit.Edit)
    import tempfile; t = tempfile.NamedTemporaryFile(suffix='.rvt', delete=False); t.write(out); t.close()
    try:
        ed = rvtedit.Edit(t.name); l = [x for x in ed.g.e.trace(E)[3] if x[1] == 'ModelPath.m_path'][0]
        n = struct.unpack_from('<I', ed.g.bj, l[2])[0]; got = bytes(ed.g.bj[l[2] + 4:l[2] + 4 + 2 * n]).decode('utf-16le')
    finally: os.unlink(t.name)
    assert got == val, (got, val)


def test_empty_segment_refused(monkeypatch):
    monkeypatch.setenv('RVTBALLET_ENABLE_LINKPATH', '1'); monkeypatch.setenv('RVTBALLET_EDIT_BACKEND', 'rvtedit')
    from rvtballet import edit
    with pytest.raises(edit.EditError): edit.apply(open(F, 'rb').read(), [{'op': 'set_link_path', 'eid': E, 'value': 'Sub\\\\x.rvt'}])
