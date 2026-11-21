"""c7x-rvtqmap item 20: honest DELETE of wall-hosted window 593207 on Autodesk Facades 2026 (accepted delete), then flip ONE byte of the writer output at N spread positions and hand it to the gate with the honest manifest: every flip must be refused (nothing written, source intact), unflipped must be accepted. Prints counts; exit 1 on any ESCAPE."""
import os, sys, tempfile, shutil, hashlib, glob, random
_T = tempfile.mkdtemp(); os.environ.update(SAVEGATE_JOURNAL=_T+'/j', SAVEGATE_CACHE=_T+'/c', RVTBALLET_SNAPSHOT_CACHE=_T+'/snap', RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_DELETE='1')
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtballet import save, edit
F = glob.glob(os.path.expanduser(os.environ.get('FLIPFILE', '~/rvt-research/corpus/2026/*Facades*.rvt')))
if not F or not save.SaveSessions().available: print('skip'); sys.exit(0)
N = int(os.environ.get('FLIPS', '12')); W = int(os.environ.get('FLIPEID', '593207'))
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
src = _T + '/src.rvt'; shutil.copy(F[0], src); h0 = sha(src)
ss = save.SaveSessions(); d = ss.doc('m', src)
op = edit.validate_op({'op': 'delete', 'eid': W})
nb, deleted = edit.apply_full(d.buf, [op]); assert nb != d.buf and deleted
m = edit.Edits(); m.ops = [op]; mf = m.manifest(deleted)
ech = save.derived_echoes(d.buf, nb, edit.compose([op]))
H = {'modified': sorted(set(mf['modified']) | {'el:%d' % i for i in ech}), 'deleted': list(mf['deleted'])}
save.save_as(ss, 'm', src, _T + '/ok.rvt', new_bytes=nb, manifest=H); print('honest delete accepted')
diff = [i for i in range(min(len(nb), len(d.buf))) if nb[i] != d.buf[i]]
random.seed(7); pos = sorted(random.sample(range(len(nb)), N // 2)) + sorted(random.sample(diff, min(N - N // 2, len(diff))) if diff else [])
res = {'refused': 0, 'ACCEPTED': []}
for p in pos:
    b = bytearray(nb); b[p] ^= 0x01; dest = _T + '/f.rvt'
    try: save.save_as(ss, 'm', src, dest, new_bytes=bytes(b), manifest=H); res['ACCEPTED'].append(p)
    except Exception as e: res['refused'] += 1; assert not os.path.exists(dest)
    if os.path.exists(dest): os.remove(dest)
    assert sha(src) == h0
print(res, 'positions', len(pos)); sys.exit(1 if res['ACCEPTED'] else 0)
