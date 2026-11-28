"""# RVT_TEST_TIMEOUT=7200. Sheet delete must not leave survivors naming deleted ids (c7x-opusmoves 2026-11-28, ESCAPE found by the j68 dangling
hunt): Autodesk Snowdon HVAC 2024 sheet 1363532 was accepted as 18 ids while ViewSheetSets 1365990/1521819 still listed the deleted DBDrawing
1363535; Structural 2024 sheet 921485 (earlier ledger VM PASS = open clean) left ViewSheetSets 924989/595944 naming 921488 and DBViewSchedule
921662 naming ScheduleInstance 921491. Revit's own deletes (twins c3xdel_sheet1363532 / c1xdel_sheetS000) drop those ids. Now: the sheet branch
nets every deleted id (refuse unless a witnessed rule rewrites the survivor) and _drop_from_sheet_set rewrites ViewSheetSet / DBViewSchedule
lists like Revit (twin-equal bytes: tests/test_sheet_delete_viewsheetset_twin.py). On the VENDOR originals: both accepted, the rewritten
survivors are declared, and the output has 0 new dangling references (rvt_dangling_out; HEAD f11f59e: HVAC 2 dangling). File name kept from the
first (refusal) version of this fix. Local Autodesk samples, skipped when absent."""
import os, sys, tempfile
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, R); sys.path.insert(0, os.path.join(R, 'tools'))
for p in ('~/rvt-research', '~/rvt-research/write-lab'): sys.path.insert(0, os.path.expanduser(p))
C = os.path.expanduser('~/rvt-research/corpus/2024/')
CASES = [(C + '42_Snowdon_Towers_Sample_HVAC.rvt', 1363532, 18, {1365990, 1521819}), (C + '43_Snowdon_Towers_Sample_Structural.rvt', 921485, 24, {924989, 595944, 921662, 925078})]
if not all(os.path.exists(c[0]) for c in CASES): print('skip'); sys.exit(0)
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_DELETE='1', RVT_CORE_NOCACHE='1')
from rvtballet import edit
import rvt_dangling_out as DO
for F, sheet, n, surv in CASES:
    src = open(F, 'rb').read(); edit.ROOM_HOLDERS[:] = []
    try: out, gone = edit.apply_full(src, [edit.validate_op({'op': 'delete', 'eid': sheet})])
    except edit.EditError as x: print('FAIL', sheet, 'refused:', str(x)[:300]); sys.exit(1)
    if len(gone) != n or not surv <= set(edit.ROOM_HOLDERS): print('FAIL', sheet, len(gone), 'ids, rewritten', edit.ROOM_HOLDERS, 'expected', n, surv); sys.exit(1)
    if open(F, 'rb').read() != src: print('FAIL original changed'); sys.exit(1)
    o = tempfile.mktemp(suffix='.rvt'); open(o, 'wb').write(out)
    try: nd = DO.new_dangling(F, o)
    finally: os.remove(o)
    if nd: print('FAIL', sheet, 'new dangling references', nd[:5]); sys.exit(1)
    print('OK sheet', sheet, n, 'ids, survivors rewritten', sorted(surv), ', 0 new dangling', flush=True)
