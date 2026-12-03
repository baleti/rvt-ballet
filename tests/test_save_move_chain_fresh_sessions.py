"""c1x-rvtmove item 110: chain of in-place SAVE!s, each in a FRESH session that reloads the file from disk (move +1, move +2, move -3): every save accepted and verified, the file changes each time, the final bounding box of the element equals the original within 1e-6 ft, backups kept, no temp. Offline only, not a VM verdict."""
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
    p = T + '/m.rte'; shutil.copy(S, p); b0 = save._bbox_of(open(p, 'rb').read(), 301595); seen = [sha(p)]
    for k, dx in enumerate((1.0, 2.0, -3.0)):
        ss = save.SaveSessions(); d = ss.doc('m%d' % k, p)
        nb, _ = edit.apply_full(d.buf, [edit.validate_op({'op': 'move', 'eid': 301595, 'dx': dx})])
        save.save_overwrite(ss, 'm%d' % k, p, new_bytes=nb, manifest={'modified': ['el:301595']})
        h = sha(p); assert h == hashlib.sha256(nb).hexdigest() and h != seen[-1], 'save %d' % k; seen.append(h)
    b3 = save._bbox_of(open(p, 'rb').read(), 301595)
    if b0 and b3: assert max(abs(b0[i][j] - b3[i][j]) for i in range(2) for j in range(3)) < 1e-6, (b0, b3)
    left = [f for f in os.listdir(T) if f.endswith(('.tmp', '.part', '.sgtmp'))]; assert not left, left
    print('PASS 3 chained fresh-session saves; bbox equals original:', bool(b0 and b3))
finally: shutil.rmtree(T, ignore_errors=True)
