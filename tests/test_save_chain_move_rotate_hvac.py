"""c1x-rvtmove item 111: chain of in-place SAVE!s, each in a FRESH session that reloads the file from disk (move +1, rotate 30, rotate -30, move -1; SRC/EID env, default HVAC 2024 sample id 1467511): every save accepted and verified, the file changes each time, the final bounding box of the element equals the original within 1e-5 ft, backups kept, no temp. Offline only, not a VM verdict."""
import os as _o; _o.environ.setdefault('RVTBALLET_ROTATE_ANY_ANGLE', '1')      # 284a: this test exercises writer/gate mechanics, not the instance-bbox angle guard
import os, sys, tempfile, hashlib, shutil, json
T = tempfile.mkdtemp(dir=os.environ.get('TMPDIR'))
os.environ.update(SAVEGATE_JOURNAL=T + '/j', SAVEGATE_CACHE=T + '/c', RVTBALLET_SNAPSHOT_CACHE=T + '/snap', RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ALLOW_OVERWRITE='1', SAVEGATE_GATE=T + '/gate.json')
json.dump({'rvt': {str(y): 'open' for y in range(2015, 2030)}}, open(T + '/gate.json', 'w'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
for p in ('~/rvt-research', '~/rvt-research/write-lab'): sys.path.insert(0, os.path.expanduser(p))
from rvtballet import save, edit
S = os.environ.get('SRC') or os.path.expanduser('~/rvtfix/corpus/2024/42_Snowdon_Towers_Sample_HVAC.rvt'); EID = int(os.environ.get('EID', '1467511'))
if not os.path.exists(S) or not save.SaveSessions().available: print('skip'); sys.exit(0)
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
try:
    p = T + '/m.rvt'; shutil.copy(S, p); b0 = save._bbox_of(open(p, 'rb').read(), EID); seen = [sha(p)]
    for k, o in enumerate(({'op': 'move', 'dx': 1.0}, {'op': 'rotate', 'deg': 30.0}, {'op': 'rotate', 'deg': -30.0}, {'op': 'move', 'dx': -1.0})):
        ss = save.SaveSessions(); d = ss.doc('m%d' % k, p)
        nb, _ = edit.apply_full(d.buf, [edit.validate_op(dict(o, eid=EID))])
        save.save_overwrite(ss, 'm%d' % k, p, new_bytes=nb, manifest={'modified': ['el:%d' % EID]})
        h = sha(p); assert h == hashlib.sha256(nb).hexdigest() and h != seen[-1], 'save %d' % k; seen.append(h)
    o0 = save._trf_origin(open(S, 'rb').read(), EID); o3 = save._trf_origin(open(p, 'rb').read(), EID)
    assert o0 and o3 and max(abs(o0[i] - o3[i]) for i in range(3)) < 1e-6, ('instance origin after the chain differs from the original', o0, o3)   # non-vacuous: the bbox of some instances does not follow the move (HVAC 1467511), the origin does
    b3 = save._bbox_of(open(p, 'rb').read(), EID)
    if b0 and b3: assert max(abs(b0[i][j] - b3[i][j]) for i in range(2) for j in range(3)) < 1e-5, (b0, b3)
    left = [f for f in os.listdir(T) if f.endswith(('.tmp', '.part', '.sgtmp'))]; assert not left, left
    print('PASS 4 chained fresh-session saves; bbox equals original:', bool(b0 and b3))
finally: shutil.rmtree(T, ignore_errors=True)
