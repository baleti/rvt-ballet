"""Delete precheck on Revit 2020-2023 (4-byte element ids): a model FamilyInstance has Element.m_ownerDBViewId = -1, stored as 0xFFFFFFFF = 4294967295.
The view-owned refusal treated only the 8-byte -1 (>= 2**62) as 'no owner', so on 2021 Arch_Link_Model every one of 80 sampled model instances was refused as
'belongs to a view (owner AnalyticalLinkType 4294967295)': delete was impossible on every pre-2024 file. The fix reads 2**31..2**32-1 as no owner.
This test, on the public Autodesk rst_basic 2021 sample: an instance with owner 4294967295 is NOT refused as view-owned; an instance owned by a real view
(small positive id) still IS refused (the 2026 title-block ESCAPE guard keeps working on 4-byte files). Fails without the fix."""
import os, sys, re
os.environ['RVTBALLET_DELETE_ANY'] = '1'      # class/year whitelist off: only the owner check is under test here (no file is written)
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..'))
SRC = os.path.expanduser('~/rvt-research/corpus/2021/24_rst_basic_sample_project.rvt')

def main():
    if not os.path.exists(SRC): print('skipped (public sample absent)'); return
    from rvtballet import edit
    for p in (edit.EL, edit.WL, os.path.expanduser('~/rvt-research')):
        if p not in sys.path: sys.path.insert(0, p)
    os.environ.setdefault('RVT_GEOM', '1')
    import rvtedit
    a = open(SRC, 'rb').read()
    ed = rvtedit.Edit(SRC); ed._deleted_ids = []
    none_id = owned_id = None
    import rvt_geometry
    fis = sorted(e for e, v in rvt_geometry.file_geometry_index(SRC).items() if str(v) == 'FamilyInstance')
    for eid in fis:
        try: tr = ed.g.e.trace(eid)
        except Exception: continue
        ov = next((l[4] for l in tr[3] if l[1] == 'Element.m_ownerDBViewId'), None)
        m = re.search(r'(\d+)', str(ov)) if ov is not None else None
        if not m: continue
        v = int(m.group(1))
        if v == 4294967295 and none_id is None: none_id = eid
        if 0 < v < 2 ** 31 and owned_id is None: owned_id = eid
        if none_id and owned_id: break
    assert none_id, 'no model FamilyInstance with owner 4294967295 found'
    try: edit._delete(ed, none_id); msg = ''
    except edit.EditError as e: msg = str(e)
    assert 'belongs to a view' not in msg, (none_id, msg)
    print('model instance', none_id, 'not refused as view-owned', ('(other refusal: %s)' % msg[:80]) if msg else '(delete accepted in memory)')
    if owned_id:
        ed = rvtedit.Edit(SRC); ed._deleted_ids = []
        try: edit._delete(ed, owned_id); msg = ''
        except edit.EditError as e: msg = str(e)
        assert 'belongs to a view' in msg, (owned_id, msg)
        print('view-owned instance', owned_id, 'still refused')
    else: print('no view-owned FamilyInstance in this sample (guard side not exercised)')
    print('OK')

if __name__ == '__main__': main()
