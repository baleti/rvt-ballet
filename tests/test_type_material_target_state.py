"""c4x-opusyears 197, synthetic (no model file): set_type_material must refuse a target MaterialElem that is moribund (being deleted),
locked, or owned by a view / family / unplaced owner (Element.m_ownerDBViewId, m_famId, m_unplacedOwnerId). Every material of the
2024 HVAC + Structural samples (169) has these at default, so a normal target is still accepted. Fails without the guard."""
import os, sys, types
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, H)
from rvtballet import edit

NONE = 'EID(18446744073709551615)'


class _S:
    def __init__(self, d): self.data = d


def _run(**state):
    st = dict(m_moribund='0', m_locked='0', m_ownerDBViewId=NONE, m_unplacedOwnerId=NONE, m_famId=NONE); st.update(state)
    tlog = [(0, 'Element.' + k, 0, 1, v) for k, v in st.items()]
    tr = {378: (None, None, {'class': 'SysMullionFamSym'}, [(0, 'Symbol.m_renderStyleId', 100, 108, 'EID(751)')]), 1075: (None, None, {'class': 'MaterialElem'}, tlog)}
    ed = types.SimpleNamespace(g=types.SimpleNamespace(e=types.SimpleNamespace(trace=lambda e: tr[e])), _rec_edit=lambda *a: None)
    m = types.ModuleType('cfb'); m.CFB = lambda b: types.SimpleNamespace(streams=lambda: {'BasicFileInfo': _S('2024'.encode('utf-16le'))})
    old_cfb = sys.modules.get('cfb'); sys.modules['cfb'] = m; hf = edit._hdr_follow; edit._hdr_follow = lambda *a, **k: None
    try:
        edit._set_type_material(ed, os.devnull, {'op': 'set_type_material', 'eid': 378, 'target': 1075}); return 'accepted'
    except edit.EditError as e: return 'refused: ' + str(e)
    finally:
        edit._hdr_follow = hf
        if old_cfb is None: sys.modules.pop('cfb', None)
        else: sys.modules['cfb'] = old_cfb


def main():
    bad = []
    r = _run(); print('normal:', r[:140])
    if r != 'accepted': bad.append('normal target refused')
    for k, v in (('m_moribund', '1'), ('m_locked', '1'), ('m_ownerDBViewId', 'EID(312)'), ('m_famId', 'EID(5000)'), ('m_unplacedOwnerId', 'EID(77)')):
        r = _run(**{k: v}); print(k, r[:140])
        if not r.startswith('refused') or 'target material 1075' not in r: bad.append(k + ' not refused')
    print('FAIL' if bad else 'PASS', bad)
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
