"""# RVT_TEST_TIMEOUT=5400. Sheet delete must not leave a ViewSheetSet naming a deleted drawing (c7x-opusmoves 2026-11-28, ESCAPE found by the
j68 dangling hunt): Autodesk Snowdon HVAC 2024 sheet 1363532 was accepted as 18 ids while ViewSheetSets 1365990/1521819 still listed the
deleted DBDrawing 1363535 (the old net only checked survivors naming the sheet id itself). Now refused, nothing changed. Same defect on
Snowdon Structural 2024 sheet 921485 (earlier ledger VM PASS = open clean, but ViewSheetSets 924989/595944 and DBViewSchedule 921662 kept the
deleted 921488/921491, which Revit's own twin c1xdel_sheetS000 drops; twin c3xdel_sheet1363532 drops 1363535 from both sets): also refused. Local Autodesk samples, skipped when absent."""
import os, sys
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, R)
for p in ('~/rvt-research', '~/rvt-research/write-lab'): sys.path.insert(0, os.path.expanduser(p))
C = os.path.expanduser('~/rvt-research/corpus/2024/')
H = C + '42_Snowdon_Towers_Sample_HVAC.rvt'; S = C + '43_Snowdon_Towers_Sample_Structural.rvt'
if not (os.path.exists(H) and os.path.exists(S)): print('skip'); sys.exit(0)
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_DELETE='1', RVT_CORE_NOCACHE='1')
from rvtballet import edit
src = open(H, 'rb').read()
try:
    edit.apply_full(src, [edit.validate_op({'op': 'delete', 'eid': 1363532})]); print('FAIL HVAC sheet 1363532 accepted (ViewSheetSet left naming 1363535)'); sys.exit(1)
except edit.EditError as x:
    if '1365990' not in str(x): print('FAIL refused for another reason:', str(x)[:300]); sys.exit(1)
if open(H, 'rb').read() != src: print('FAIL original changed'); sys.exit(1)
src2 = open(S, 'rb').read()
try: edit.apply_full(src2, [edit.validate_op({'op': 'delete', 'eid': 921485})]); print('FAIL Structural sheet 921485 accepted (ViewSheetSets 924989/595944 + schedule 921662 left naming deleted ids)'); sys.exit(1)
except edit.EditError as x:
    if '924989' not in str(x) and '595944' not in str(x): print('FAIL Structural refused for another reason:', str(x)[:300]); sys.exit(1)
if open(S, 'rb').read() != src2: print('FAIL Structural original changed'); sys.exit(1)
print('OK sheet deletes refused: HVAC 1363532 (ViewSheetSet 1365990), Structural 921485 (ViewSheetSets/schedule); originals unchanged')
