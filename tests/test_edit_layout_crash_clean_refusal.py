"""c2x-rvtquery 2026-11-19: a struct.error from the edit backend (short record layout, seen on a workshared 2011 MEP file: link path edit and move crashed with 'unpack_from requires a buffer of at least 36 bytes') must surface as EditError, never a raw crash, and write nothing.
(a) synthetic: backend patched to raise struct.error; (b) real file when RVT_WS_SAMPLE and RVT_WS_LINK_EID are set (local only)."""
import os, struct, pytest
from rvtballet import edit

def test_struct_error_becomes_edit_error(monkeypatch):
    def boom(a, b, ops): raise struct.error('unpack_from requires a buffer of at least 36 bytes')
    monkeypatch.setattr(edit, '_apply_rvtedit', boom); monkeypatch.setattr(edit, '_apply_wledit', boom)
    with pytest.raises(edit.EditError, match='nothing was written'): edit.apply_full(b'x' * 16, [{'op': 'move', 'eid': 1, 'dx': 1.0, 'dy': 0.0, 'dz': 0.0}])

F, E = os.environ.get('RVT_WS_SAMPLE'), os.environ.get('RVT_WS_LINK_EID')
@pytest.mark.skipif(not (F and E and os.path.exists(F)), reason='needs RVT_WS_SAMPLE / RVT_WS_LINK_EID')
def test_real_workshared_link_edit_refused_cleanly(monkeypatch):
    monkeypatch.setenv('RVTBALLET_EDIT_BACKEND', 'rvtedit'); monkeypatch.setenv('RVTBALLET_ENABLE_LINKPATH', '1')
    with pytest.raises(edit.EditError): edit.apply_full(open(F, 'rb').read(), [edit.validate_op({'op': 'set_link_path', 'eid': int(E), 'value': 'X\\y.rvt'})])
