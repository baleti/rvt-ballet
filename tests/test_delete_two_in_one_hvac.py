"""# RVT_TEST_TIMEOUT=3000. c7x-opusmoves 2026-11-29 (queue 42): two deletes in ONE save, both accepted by the default edit layer (Autodesk Snowdon HVAC 2024):
DBViewSchedule 1542828 (cascade, 9 ids in the j72 hunt) + TextNote 1478371 (1 id). Both sets must be gone, no id deleted twice, the readback gate must pass,
and adding a delete of an id the schedule cascade already removes must give the same set (overlap, no double delete, no crash). Replaces the mechanics part
of test_delete_two_in_one, whose wall pair is now refused at edit time. Skips when the sample is absent."""
import os, sys, tempfile, shutil
_T = tempfile.mkdtemp(); os.environ.update(SAVEGATE_JOURNAL=_T + '/j', SAVEGATE_CACHE=_T + '/c', RVTBALLET_SNAPSHOT_CACHE=_T + '/snap', RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_DELETE='1')
for k in ('RVTBALLET_DELETE_ANY', 'RVTBALLET_DELETE_YEAR_ANY'): os.environ.pop(k, None)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SRC = os.path.expanduser('~/rvt-research/corpus/2024/42_Snowdon_Towers_Sample_HVAC.rvt'); S, T = 1542828, 1478371
from rvtballet import save, edit
if not os.path.exists(SRC) or not save.SaveSessions().available: print('skip'); sys.exit(0)
try:
    src = os.path.join(_T, 's.rvt'); shutil.copy(SRC, src); d = save.SaveSessions().doc('m', src)
    one, g1 = edit.apply_full(d.buf, [edit.validate_op({'op': 'delete', 'eid': S})])
    ops = [edit.validate_op({'op': 'delete', 'eid': e}) for e in (S, T)]
    nb, dl = edit.apply_full(d.buf, ops)
    assert S in dl and T in dl and len(dl) == len(set(dl)) and set(dl) == set(g1) | {T}, (sorted(dl), sorted(g1))
    save._readback(d.buf, nb, ops); print('two deletes in one save OK:', len(dl), 'ids, readback passed')
    extra = [e for e in g1 if e != S][:1]
    if extra:
        nb2, dl2 = edit.apply_full(d.buf, ops + [edit.validate_op({'op': 'delete', 'eid': extra[0]})])
        assert len(dl2) == len(set(dl2)) and set(dl2) == set(dl), (sorted(dl2), sorted(dl)); print('overlap delete of cascaded id', extra[0], 'OK, same set')
    print('PASS')
finally: shutil.rmtree(_T, ignore_errors=True)
