"""c1x-rvtmove item 102: two sessions load the SAME original; session A saves a move in place and finishes; session B (stale, loaded before A saved) then tries its own different move in place.
B must be refused (stale load), the file must stay byte-identical to A's verified output, no temp left. Offline only, not a VM verdict."""
import os, sys, tempfile, hashlib, shutil, json
os.environ.setdefault("RVTBALLET_ROOMBOUND_WITH_ROOMS", "1")  # c2x-rvtdiff 117: guards something other than the room rule (q91 refused the cols2 column move at setup)
T = tempfile.mkdtemp(dir=os.environ.get('TMPDIR'))
os.environ.update(SAVEGATE_JOURNAL=T + '/j', SAVEGATE_CACHE=T + '/c', RVTBALLET_SNAPSHOT_CACHE=T + '/snap', RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ALLOW_OVERWRITE='1', SAVEGATE_GATE=T + '/gate.json')
json.dump({'rvt': {str(y): 'open' for y in range(2015, 2030)}}, open(T + '/gate.json', 'w'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
for p in ('~/rvt-research', '~/rvt-research/write-lab'): sys.path.insert(0, os.path.expanduser(p))
from rvtballet import save, edit
S = os.path.expanduser('~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte')
if not os.path.exists(S) or not save.SaveSessions().available: print('skip'); sys.exit(0)
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
try:
    p = T + '/m.rte'; shutil.copy(S, p); h0 = sha(p)
    A, B = save.SaveSessions(), save.SaveSessions()
    dA, dB = A.doc('m', p), B.doc('m', p)
    mv = lambda dx: edit.validate_op({'op': 'move', 'eid': 301595, 'dx': dx})
    nbA, _ = edit.apply_full(dA.buf, [mv(1.0)]); nbB, _ = edit.apply_full(dB.buf, [mv(2.0)])
    save.save_overwrite(A, 'm', p, new_bytes=nbA, manifest={'modified': ['el:301595']})
    hA = sha(p); assert hA == hashlib.sha256(nbA).hexdigest() and hA != h0, 'A did not land'
    try: save.save_overwrite(B, 'm', p, new_bytes=nbB, manifest={'modified': ['el:301595']}); raise SystemExit('FAIL: stale session B overwrote A')
    except SystemExit: raise
    except Exception as e: err = type(e).__name__
    assert sha(p) == hA, "A's output was damaged by the stale save"
    left = [f for f in os.listdir(T) if f.endswith(('.tmp', '.part', '.sgtmp'))]; assert not left, left
    print('PASS late stale loser refused:', err)
finally: shutil.rmtree(T, ignore_errors=True)
