"""c2x-opusmoves 2026-12-03: ProfileRoof delete is enabled on Revit 2026 files after VM judge1 strict PASS on 3 template files with BOTH
roof kinds (Sloped Glazing q119/q123, basic compound roofs q128/q130: Construction, Precast CHS, Precast CSY) and Revit's own delete set ==
ours (q129). Without any research override the 2026 Construction twin roof delete must be accepted and remove the roof. 2025 stays refused
by the year gate (basic roofs on Precast 2025 empty a compressed member; product refuses them, only the lab member drop passes)."""
import os, sys, tempfile
_T = tempfile.mkdtemp(); os.environ.update(SAVEGATE_JOURNAL=_T+'/j', SAVEGATE_CACHE=_T+'/c', RVTBALLET_SNAPSHOT_CACHE=_T+'/snap', RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_DELETE='1', RVT_CORE_NOCACHE='1')
for k in ('RVTBALLET_DELETE_ANY', 'RVTBALLET_DELETE_YEAR_ANY'): os.environ.pop(k, None)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
for p in (os.path.expanduser('~/rvt-research'), os.path.expanduser('~/rvt-research/write-lab')): sys.path.insert(0, p)
from rvtballet import edit
CASES = [(2025, '~/c2x-diff/c2rf25/after.rte', 302646), (2026, '~/c2x-diff/c2rf26/after.rte', 303689)]
ran = 0
for y, f, rid in CASES:
    f = os.path.expanduser(f)
    if not os.path.exists(f): print('skip', y); continue
    try: out, gone = edit.apply_full(open(f, 'rb').read(), [edit.validate_op({'op': 'delete', 'eid': rid})]); msg = ''
    except edit.EditError as e: msg = str(e); gone = ()
    if y == 2025: assert 'not VM-verified on Revit 2025' in msg, (y, msg[:200]); ran += 1; continue
    assert 'not VM-verified on Revit %d' % y not in msg, (y, msg[:200])
    assert not msg and rid in gone, (y, msg[:200])
    ran += 1
print('OK' if ran else 'skip')
