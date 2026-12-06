"""c1x-rvtsave 463: in-place SAVE! of a Mark string at length boundaries (1, 126-129, 254-257, 511/512, 1000, 4095-4097, 20000), exact readback after save: save 200 with 0 unexpected diffs and backup == original, or clean refusal with source untouched. Synthetic 2024 .rte; skipped when absent."""
import atexit, shutil as _sh, tempfile as _tf
_made = []
_mkd0 = _tf.mkdtemp
def _mkd(*a, **k):
    d = _mkd0(*a, **k); _made.append(d); return d
_tf.mkdtemp = _mkd; atexit.register(lambda: [_sh.rmtree(d, ignore_errors=True) for d in _made])
import os, sys, asyncio, tempfile, hashlib, shutil, json, signal, resource
_T = tempfile.mkdtemp(); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
os.environ['RVTBALLET_ALLOW_OVERWRITE'] = '1'; json.dump({'rvt': {'2024': 'open'}}, open(_T + '/gate.json', 'w')); os.environ['SAVEGATE_GATE'] = _T + '/gate.json'
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, HERE)
SRC = os.path.expanduser('~/rvt-research/corpus/2024/71_Construction-DefaultMetric.rte')
from rvtballet import server, save
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
async def run():
    from aiohttp.test_utils import TestClient, TestServer
    vals = ['y' * n for n in (tuple(int(x) for x in os.environ['STRLEN_LENS'].split(',')) if os.environ.get('STRLEN_LENS') else (1, 126, 127, 128, 129, 254, 255, 256, 257, 511, 512, 1000, 4095, 4096, 4097, 20000))]      # STRLEN_LENS=32767,32768,... (c7x-opusmoves 199: 16-bit length edges)
    done = 0; refused = 0
    pr0 = save._read_params(open(SRC, 'rb').read()); old = pr0[1246]['params']['Mark']
    for i, v in enumerate(vals):
        d = os.path.join(_T, 'w%d' % i); os.makedirs(d); src = os.path.join(d, 'p.rvt'); shutil.copy(SRC, src); h0 = sha(src); md = os.path.join(_T, 'm%d' % i); os.makedirs(md)
        models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
        async with TestClient(TestServer(server.make_app(models))) as c:
            await c.get('/api/m/m/saveinfo')
            r = await c.post('/api/m/m/edit', json={'op': 'set_string', 'eid': 1246, 'param': 'Mark', 'value': v, 'match': old}); t = await r.text()
            if r.status != 200:
                print(repr(v[:6]), len(v), 'edit refused', r.status, t[:80]); assert len(v) > 4096, 'unexpected refusal'; assert sha(src) == h0; refused += 1; continue
            r = await c.post('/api/m/m/save', json={}); j = await r.json()
            print(repr(v[:6]), len(v), '->', r.status, j.get('code') or j.get('verify', {}).get('n_unexpected'), str(j.get('error'))[:400])
            if r.status == 200:
                assert j['verify']['n_unexpected'] == 0 and sha(src) != h0 and sha(j['backup']) == h0; done += 1
                assert save._read_params(open(src, 'rb').read())[1246]['params']['Mark'] == v, 'readback differs'
            else: assert sha(src) == h0, 'refused save changed the source'; assert len(v) >= 4095, 'short string refused'; refused += 1
    assert done + refused == len(vals) and done >= (0 if os.environ.get('STRLEN_LENS') else 12), (done, refused); print('OK accepted', done, 'refused', refused)
if not os.path.exists(SRC) or not save.SaveSessions().available: print('skip')
else: asyncio.run(run())
