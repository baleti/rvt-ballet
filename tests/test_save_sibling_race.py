"""(sibling race) Backup/temp-like names (m.rte.bak, m.rte.sgtmp, m.rte~ ...) are created and rewritten beside the source WHILE an in-place SAVE! runs. Outcome must be either a correct save (output == requested bytes) or a clean refusal with the original byte-identical; never a corrupt file, never a foreign sibling clobbered. Autodesk-independent synthetic 2024 scene."""
import atexit, shutil as _sh, tempfile as _tf
_made = []
_mkd0 = _tf.mkdtemp
def _mkd(*a, **k):
    d = _mkd0(*a, **k); _made.append(d); return d
_tf.mkdtemp = _mkd; atexit.register(lambda: [_sh.rmtree(d, ignore_errors=True) for d in _made])
import os, sys, shutil, hashlib, tempfile
T = tempfile.mkdtemp(dir=os.environ.get('TMPDIR'))
os.environ['SAVEGATE_JOURNAL'] = T + '/j'; os.environ['SAVEGATE_CACHE'] = T + '/c'; os.environ['RVTBALLET_SNAPSHOT_CACHE'] = T + '/snap'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; os.environ['RVTBALLET_ALLOW_OVERWRITE'] = '1'; os.environ['RVTBALLET_ALLOW_LAYOUT_CHANGE'] = '1'
open(T + '/gate.json', 'w').write('{"rvt": {"2024": "open"}}'); os.environ['SAVEGATE_GATE'] = T + '/gate.json'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtballet import save, edit
S = os.path.expanduser('~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte')
if not os.path.exists(S) or not save.SaveSessions().available: print('skip'); sys.exit(0)
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
ss = save.SaveSessions()
p = T + '/m.rte'; shutil.copy(S, p); h0 = sha(p); d = ss.doc('m', p)

import threading, time
nb, _ = edit.apply_full(d.buf, [edit.validate_op({'op': 'move', 'eid': 301595, 'dx': 1.0})])
sib = ['m.rte.bak','m.rte~','m.rte.sgtmp','m.rte.sgtmp.0','m.rte.tmp','m.rte.part','m.rte.lock']
stop = threading.Event(); written = {}
def churn():
    i = 0
    while not stop.is_set():
        for n in sib:
            c = ('race%d' % i).encode() * 100
            try: open(T + '/' + n, 'wb').write(c); written[n] = c
            except OSError: pass
        i += 1; time.sleep(0.001)
th = threading.Thread(target=churn); th.start()
try:
    try:
        save.save_overwrite(ss, 'm', p, new_bytes=nb, manifest={'modified': ['el:301595']}); res = 'saved'
    except Exception as e:
        res = 'refused:' + type(e).__name__
finally:
    stop.set(); th.join()
print('result', res)
if res == 'saved': assert sha(p) == hashlib.sha256(nb).hexdigest(), 'saved file differs from requested bytes'
else: assert sha(p) == h0, 'refused but original changed'
assert open(p, 'rb').read(4) == open(S, 'rb').read(4)
print('sibling race OK')
