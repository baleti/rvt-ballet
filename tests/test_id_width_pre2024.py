"""Element-id fields are 4 bytes in Revit 2020-2023 records and 8 bytes from 2024 (Autodesk rst_basic 2021 vs Snowdon Structural 2024).
edit._field64 used to read 8-byte fields only, so on every pre-2024 record it returned None: the derived-symbol guards (change_type, set_type_num, set_type_eid)
then took any pre-2024 symbol for 'not derived' (escape direction, held only by the 2024/2026 year gates). Now width-aware, with 'no element' checked by _noid.
Fails without the fix (None on 2021). Checks: instance -> FamilySymbol id read on both widths, the symbol's m_masterId is 'no element' on both, change_type stays year-refused on 2021."""
import os, sys, glob
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtballet import edit as E
sys.path[:0] = [E.WL, os.path.expanduser('~/rvt-research'), os.path.expanduser('~/rvt-research/edit-lab')]
import rvtedit, rvt_geometry as G

def one(f, width):
    ed = rvtedit.Edit(f); ix = G.file_geometry_index(f)
    fi = sorted(e for e, v in ix.items() if str(v) == 'FamilyInstance')[:3]; assert fi, f
    for e in fi:
        tr = [l for l in ed.g.e.trace(e)[3] if l[1] == 'FamilyInstance.m_masterSymbolId']
        assert tr and tr[0][3] - tr[0][2] == width, (f, e, tr[:1])
        sym, w = E._field_w(ed, e, 'FamilyInstance.m_masterSymbolId')
        assert w == width and sym == E._eid_val(tr[0][4]) and E._field64(ed, e, 'FamilyInstance.m_masterSymbolId') == sym, (f, e, sym, w)
        assert ed.g.e.trace(sym)[2].get('class') == 'FamilySymbol', (f, sym)
        fam = E._field64(ed, sym, 'FamilySymbol.m_familyId'); assert fam and not E._noid(fam), (f, sym, fam)
        mid = E._field64(ed, sym, 'FamilySymbol.m_masterId'); assert mid is not None and E._noid(mid), (f, sym, mid)
    return ed, fi[0], sym

def test_id_width():
    c = os.path.expanduser('~/rvt-research/corpus')
    f21 = (glob.glob(c + '/2021/*rst_basic*.rvt') or [None])[0]; f24 = (glob.glob(c + '/2024/*Snowdon*Structural*.rvt') or [None])[0]
    assert f21 and f24, 'Autodesk samples missing'
    ed, e, sym = one(f21, 4); one(f24, 8)
    try: E._change_type(ed, {'op': 'change_type', 'eid': e, 'type_eid': sym}); raise AssertionError('change_type must stay refused on 2021')
    except E.EditError as x: assert '2024/2026' in str(x) or 'change_type is refused' in str(x), x      # change_type is now refused for every year (geometry not regenerated); either refusal is correct
    print('PASS')

if __name__ == '__main__': test_id_width()
