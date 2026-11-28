"""# RVT_TEST_TIMEOUT=3600. Last-room delete resets the plan holder's regen metadata like Revit (c7x-opusmoves 2026-11-28). Revit twins
opm_rmdel24_301553 / opm_rmdel25_302644 / opus_delroom26 (Construction templates 2024/2025/2026 + one API room on level 5943, Revit's own delete):
holder 441 header loses all regen wildcards but the first, m_hasNonDetermRegenChildren 1 -> 0, flag bit 0x1000 cleared; 2024/2025 also drop the
level from m_deletion. Before: removed sets equal but holder header 177/179/179 B vs Revit 149/149/157. Now: removed set, holder record (after
the A back-link) and header == Revit on all three. Room cascade opt-in RVTBALLET_DELETE_ROOM_CASCADE=1. Local twins, skipped when absent."""
import os, sys, tempfile
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, R)
for p in ('~/rvt-research', '~/rvt-research/write-lab', '~/rvt-research/edit-lab'): sys.path.insert(0, os.path.expanduser(p))
X = os.path.expanduser('~/c2x-diff/')
CASES = [('opm_rmdel24_301553', 301553), ('opm_rmdel25_302644', 302644), ('opus_delroom26', 303693)]
if not all(os.path.exists(X + d + '/base.rte') and os.path.exists(X + d + '/after.rte') for d, _ in CASES): print('skip'); sys.exit(0)
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_DELETE='1', RVT_CORE_NOCACHE='1', RVTBALLET_DELETE_ROOM_CASCADE='1', RVTBALLET_DELETE_YEAR_ANY='1'); os.environ.setdefault('RVT_GEOM', '1')
from rvtballet import edit
import rvt_xcache, rvtedit
ids = lambda p: {int(k[0]) for k in rvt_xcache.get_x_ro(p)['recs']}
for d, room in CASES:
    D = X + d + '/'; edit.ROOM_HOLDERS[:] = []
    out, gone = edit.apply_full(open(D + 'base.rte', 'rb').read(), [edit.validate_op({'op': 'delete', 'eid': room})])
    if sorted(gone) != sorted(ids(D + 'base.rte') - ids(D + 'after.rte')) or edit.ROOM_HOLDERS != [441]: print('FAIL', d, 'removed/holders', sorted(gone), edit.ROOM_HOLDERS); sys.exit(1)
    o = tempfile.mktemp(suffix='.rte'); open(o, 'wb').write(out)
    try:
        a, b = rvtedit.Edit(o).g.template(441), rvtedit.Edit(D + 'after.rte').g.template(441)
        if bytes(a['rec'])[4:] != bytes(b['rec'])[4:]: print('FAIL', d, 'holder record differs'); sys.exit(1)
        if bytes(a['hdr']) != bytes(b['hdr']): print('FAIL', d, 'holder header differs', len(a['hdr']), len(b['hdr'])); sys.exit(1)
    finally: os.remove(o)
    print('OK', d, 'room', room, len(gone), 'ids; holder 441 record+header == Revit', flush=True)
