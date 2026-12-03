"""c1x-rvtmove item 108: in-place move SAVE! when the savegate has this Revit year closed / absent / 'refuse': must be refused, source byte-identical, no temp, no backup dir. Offline only, not a VM verdict."""
import os, sys, tempfile, hashlib, shutil, json
os.environ.setdefault("RVTBALLET_ROOMBOUND_WITH_ROOMS", "1")  # c2x-rvtdiff 117: guards something other than the room rule (q91 refused the cols2 column move at setup)
T = tempfile.mkdtemp(dir=os.environ.get('TMPDIR'))
os.environ.update(SAVEGATE_JOURNAL=T + '/j', SAVEGATE_CACHE=T + '/c', RVTBALLET_SNAPSHOT_CACHE=T + '/snap', RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ALLOW_OVERWRITE='1', SAVEGATE_GATE=T + '/gate.json')
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
for p in ('~/rvt-research', '~/rvt-research/write-lab'): sys.path.insert(0, os.path.expanduser(p))
from rvtballet import save, edit
S = os.path.expanduser('~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte')
json.dump({'rvt': {str(y): 'open' for y in range(2015, 2030)}}, open(T + '/gate.json', 'w'))
if not os.path.exists(S) or not save.SaveSessions().available: print('skip'); sys.exit(0)
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
try:
    p = T + '/m.rte'; shutil.copy(S, p); h0 = sha(p)
    ss = save.SaveSessions(); d = ss.doc('m', p)
    nb, _ = edit.apply_full(d.buf, [edit.validate_op({'op': 'move', 'eid': 301595, 'dx': 1.0})])
    for label, gate in (('absent', {'rvt': {}}), ('closed', {'rvt': {'2024': 'closed'}}), ('refuse', {'rvt': {'2024': 'refuse'}}), ('empty', {})):
        json.dump(gate, open(T + '/gate.json', 'w'))
        try: save.save_overwrite(ss, 'm', p, new_bytes=nb, manifest={'modified': ['el:301595']}); raise SystemExit('FAIL: saved with gate %s' % label)
        except SystemExit: raise
        except Exception as e: err = type(e).__name__
        assert sha(p) == h0, label + ': source changed'
        left = [f for f in os.listdir(T) if f.endswith(('.tmp', '.part', '.sgtmp'))]; assert not left, left
        print(label, 'refused', err)
    print('PASS')
finally: shutil.rmtree(T, ignore_errors=True)
