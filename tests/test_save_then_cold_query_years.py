"""c1x-rvtmatrix 91: Autodesk Construction templates 2025 and 2026, in-place SAVE! of a Comments edit, then cold `rvt-ballet counts` must exit 0 with no gzip CRC WARNING and the same counts as before; restore returns the original bytes. Reader floor, not a Revit VM verdict."""
import os, sys, glob, shutil, hashlib, tempfile, json, atexit, subprocess
T = tempfile.mkdtemp(dir=os.environ.get('TMPDIR')); atexit.register(shutil.rmtree, T, True)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
for _p in ('~/rvt-research', '~/rvt-research/write-lab', '~/rvt-research/edit-lab'): sys.path.insert(0, os.path.expanduser(_p))
json.dump({'rvt': {y: 'open' for y in ('2025', '2026')}}, open(T + '/gate.json', 'w'))
os.environ.update(SAVEGATE_JOURNAL=T + '/j', SAVEGATE_CACHE=T + '/c', RVTBALLET_SNAPSHOT_CACHE=T + '/s', RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ALLOW_OVERWRITE='1', SAVEGATE_GATE=T + '/gate.json')
import rvt_params
from rvtballet import save
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
g = lambda x: (x.get('params', x) if isinstance(x, dict) else {})
def cold(p):
    r = subprocess.run(['rvt-ballet', 'counts', p, '--json'], capture_output=True, text=True, timeout=900); return r.returncode, r.stdout, r.stderr
bad = n = 0
for y in (2025, 2026):
    fs = glob.glob(os.path.expanduser('~/rvtfix/corpus/%d/*Construction-DefaultMetric.rte' % y))
    if not fs: continue
    p = os.path.join(T, 'c%d.rte' % y); shutil.copy(fs[0], p); h0 = sha(p); c0 = cold(p)
    E = next(e for e, d in rvt_params.params(p).items() if g(d).get('Comments') == '')
    ss = save.SaveSessions(); ss.doc('m', p); save.add_edit(ss, 'm', p, {'op': 'set_string', 'eid': E, 'param': 'Comments', 'value': 'cold'})
    try: save.save_overwrite(ss, 'm', p); res = 'accepted'
    except Exception as e: res = 'refused ' + type(e).__name__
    c1 = cold(p); ok = c0[0] == 0 and c1[0] == 0 and 'WARNING' not in c0[2] + c1[2] and c1[1] == c0[1] and (res != 'accepted' or sha(p) != h0)
    if res == 'accepted': save.restore_backup(ss, 'r', p, next(b['n'] for b in save.backups(p))); ok = ok and sha(p) == h0
    else: ok = ok and sha(p) == h0
    print(y, res, c0[0], c1[0], 'OK' if ok else 'FINDING', flush=True); bad += not ok; n += 1; ss.close()
assert n and not bad, (n, bad); print('OK', n)
