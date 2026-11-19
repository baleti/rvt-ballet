"""c2x-rvtquery 2026-11-19 SEVERITY 1 (gate ESCAPE): a record that has copies in several partitions (Revit 2026 Structural sample, link type 576455, copies in partitions 38/39/41) edited in ONE partition only
(set_link_load False with PART=Partitions/38; the edit tool itself refuses this without PART) is ACCEPTED by save_overwrite with manifest modified=[el:576455]; Revit may read an unchanged copy (VM 2026-11-13: silent no-op).
Expected: refused. Marked xfail(strict) so a gate fix is noticed. Slow (minutes); local sample RVT_STRUCT_2026 (Autodesk sample, default ~/rvt-research/corpus/2026/55_Snowdon_Towers_Sample_Structural.rvt)."""
import os, sys, shutil, tempfile, pytest
F = os.path.expanduser(os.environ.get('RVT_STRUCT_2026', '~/rvt-research/corpus/2026/55_Snowdon_Towers_Sample_Structural.rvt')); EID = 576455
pytestmark = pytest.mark.skipif(not os.path.exists(F) or not os.environ.get('RVT_SLOW'), reason='needs the sample and RVT_SLOW=1')

@pytest.mark.xfail(strict=True, raises=pytest.fail.Exception, reason='KNOWN ESCAPE: gate accepts a record edited in only one of its partition copies')
def test_one_partition_only_edit_is_refused(monkeypatch):
    T = tempfile.mkdtemp(); monkeypatch.setenv('SAVEGATE_JOURNAL', T + '/j'); monkeypatch.setenv('SAVEGATE_CACHE', T + '/c'); monkeypatch.setenv('RVTBALLET_ALLOW_OVERWRITE', '1')
    monkeypatch.setenv('RVTBALLET_EDIT_BACKEND', 'rvtedit'); monkeypatch.setenv('RVTBALLET_ENABLE_LINKLOAD', '1'); open(T + '/g.json', 'w').write('{"rvt": {"*": "open"}}'); monkeypatch.setenv('SAVEGATE_GATE', T + '/g.json')
    from rvtballet import edit, save
    b = open(F, 'rb').read(); monkeypatch.setenv('PART', 'Partitions/38')
    nb, _ = edit.apply_full(b, [edit.validate_op({'op': 'set_link_load', 'eid': EID, 'value': False})]); monkeypatch.delenv('PART')
    p = T + '/t.rvt'; shutil.copy(F, p); ss = save.SaveSessions(); ss.doc('m', p)
    try:
        with pytest.raises(Exception): save.save_overwrite(ss, 'm', p, new_bytes=bytes(nb), manifest={'modified': ['el:%d' % EID]})
    finally: shutil.rmtree(T, ignore_errors=True)
