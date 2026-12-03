"""c1x-rvtmove item 104: in-place move SAVE! when the source path has spaces, unicode and a very long (200 char) name: saved == verified output or cleanly refused with source intact; no temp left. Offline only, not a VM verdict."""
import os, sys, tempfile, hashlib, shutil, json, time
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
    for name in ('my model  v2 (final).rte', 'Grüße_建筑_дом.rte', 'x' * 200 + '.rte'):
        p = T + '/' + name; shutil.copy(S, p); h0 = sha(p)
        ss = save.SaveSessions(); d = ss.doc(name, p)
        nb, _ = edit.apply_full(d.buf, [edit.validate_op({'op': 'move', 'eid': 301595, 'dx': 1.0})])
        try:
            save.save_overwrite(ss, name, p, new_bytes=nb, manifest={'modified': ['el:301595']}); res = 'SAVED'
            assert sha(p) == hashlib.sha256(nb).hexdigest(), name + ': file is not the verified output'
        except AssertionError: raise
        except Exception as e:
            res = 'REFUSED ' + type(e).__name__; assert sha(p) == h0, name + ': refused but source changed'
        left = [f for f in os.listdir(T) if f.endswith(('.tmp', '.part', '.sgtmp'))]; assert not left, left
        print(name, res)
    print('PASS')
finally: shutil.rmtree(T, ignore_errors=True)
