"""# RVT_TEST_TIMEOUT=5400. Sheet delete drops the drawing from ViewSheetSets like Revit (c7x-opusmoves 2026-11-28). Revit twin
c3xdel_sheet1363532 (Autodesk Snowdon HVAC 2024, Revit's own Delete of sheet 1363532): ViewSheetSets 1365990/1521819 lose DBDrawing 1363535
from OrderedViewSheetList.m_dbDrawingIds and from their header parent lists. Also c1xdel_sheetS000 (Snowdon Structural 2024 sheet 921485): ViewSheetSets 924989/595944 drop 921488 and DBViewSchedule 921662
drops ScheduleInstance 921491 from m_mainScheduleInstanceIds. Ours: removed set == Revit's, and the rewritten survivor records
(record bytes after the A back-link, incl. Adler stamp + length, and header bytes) == Revit's. Local Autodesk sample twin, skipped when absent."""
import os, sys, tempfile
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, R)
for p in ('~/rvt-research', '~/rvt-research/write-lab', '~/rvt-research/edit-lab'): sys.path.insert(0, os.path.expanduser(p))
CASES = [('c3xdel_sheet1363532', 1363532, (1365990, 1521819)), ('c1xdel_sheetS000', 921485, (924989, 595944, 921662, 925078))]
X = os.path.expanduser('~/c2x-diff/')
if not all(os.path.exists(X + d + '/base.rvt') and os.path.exists(X + d + '/after.rvt') for d, _, _ in CASES): print('skip'); sys.exit(0)
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_DELETE='1', RVT_CORE_NOCACHE='1'); os.environ.setdefault('RVT_GEOM', '1')
from rvtballet import edit
import rvt_xcache, rvtedit
ids = lambda p: {int(k[0]) for k in rvt_xcache.get_x_ro(p)['recs']}
for d, sheet, surv in CASES:
    D = X + d + '/'; revit = sorted(ids(D + 'base.rvt') - ids(D + 'after.rvt')); edit.ROOM_HOLDERS[:] = []; edit.HDR_DROPS.clear()
    try: out, gone = edit.apply_full(open(D + 'base.rvt', 'rb').read(), [edit.validate_op({'op': 'delete', 'eid': sheet})])
    except edit.EditError as x: print('FAIL', d, 'refused:', str(x)[:300]); sys.exit(1)
    if sorted(gone) != revit: print('FAIL', d, 'removed', sorted(gone)[:30], 'revit', revit[:30]); sys.exit(1)
    if not set(surv) <= set(edit.ROOM_HOLDERS): print('FAIL', d, 'rewritten', edit.ROOM_HOLDERS, 'expected', surv); sys.exit(1)
    o = tempfile.mktemp(suffix='.rvt'); open(o, 'wb').write(out)
    try:
        a, b = rvtedit.Edit(o), rvtedit.Edit(D + 'after.rvt')
        for t in surv:
            ta, tb = a.g.template(t), b.g.template(t)
            if bytes(ta['rec'])[4:] != bytes(tb['rec'])[4:]: print('FAIL', d, t, 'record differs from Revit'); sys.exit(1)      # [0:4] = A back-link (length of the previous item: layout, Revit re-serialises)
            if bytes(ta['hdr']) != bytes(tb['hdr']): print('FAIL', d, t, 'header differs from Revit', len(ta['hdr']), len(tb['hdr'])); sys.exit(1)
        for t in sorted(edit.HDR_DROPS):      # survivors whose header parent lists lost removed ids (e.g. HVAC 1363463 m_regenOnly)
            if bytes(a.g.template(t)['hdr']) != bytes(b.g.template(t)['hdr']): print('FAIL', d, 'survivor', t, 'header differs from Revit'); sys.exit(1)
    finally: os.remove(o)
    print('OK', d, 'header-dropped survivors == Revit:', len(edit.HDR_DROPS), 'sheet', sheet, 'delete: %d ids == Revit; rewritten survivors %s record+header == Revit twin' % (len(gone), list(surv)), flush=True)
# full changed-set check (every header of the partition byte-equal, every record's decoded fields): nothing changed that Revit did not change and vice versa
sys.path.insert(0, os.path.join(R, 'tools')); import rvt_twin_delete_compare as TC
for d, sheet, surv in CASES:
    if TC.main(X + d, sheet) != 0: print('FAIL', d, 'changed sets differ from Revit (see above)'); sys.exit(1)
print('OK changed sets == Revit on both twins')
