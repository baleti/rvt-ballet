"""c4x-opusyears 160: set_type_material rewrites Symbol.m_renderStyleId and swaps the old material for the new one in the header parent
list (_hdr_follow). If another field of the same record still names the old material, the header would lose a parent the record still
uses: refused, nothing written. Synthetic trace log, no model file (the year comes from a stub cfb module)."""
import os, sys, types
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, H)
from rvtballet import edit


class _S:
    def __init__(self, d): self.data = d


def _run(second):
    log = [(0, 'Symbol.m_renderStyleId', 100, 108, 'EID(751)')] + ([(0, 'NamedParam.m_elemId', 200, 208, 'EID(751)')] if second else [])
    tr = {378: (None, None, {'class': 'SysMullionFamSym'}, log), 1075: (None, None, {'class': 'MaterialElem'}, [])}
    written = []
    ed = types.SimpleNamespace(g=types.SimpleNamespace(e=types.SimpleNamespace(trace=lambda e: tr[e])), _rec_edit=lambda e, p: written.append(e))
    m = types.ModuleType('cfb'); m.CFB = lambda b: types.SimpleNamespace(streams=lambda: {'BasicFileInfo': _S('2024'.encode('utf-16le'))})
    old_cfb = sys.modules.get('cfb'); sys.modules['cfb'] = m; hf = edit._hdr_follow; edit._hdr_follow = lambda *a, **k: None
    try:
        edit._set_type_material(ed, os.devnull, {'op': 'set_type_material', 'eid': 378, 'target': 1075})
        return 'accepted', '', written
    except edit.EditError as e: return 'refused', str(e), written
    finally:
        edit._hdr_follow = hf
        if old_cfb is None: sys.modules.pop('cfb', None)
        else: sys.modules['cfb'] = old_cfb


def test_second_field_refused():
    r, msg, w = _run(True)
    assert r == 'refused' and 'another field' in msg and not w, (r, msg)


def test_single_field_accepted():
    r, msg, w = _run(False)
    assert r == 'accepted' and w == [378], (r, msg)


if __name__ == '__main__':
    test_second_field_refused(); test_single_field_accepted(); print('ok')
