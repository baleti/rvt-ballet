"""c1x-rvtsave item 450: in-place SAVE! of a Mark on the 2024 Snowdon HVAC sample (eid 1365188 HRU202 -> HRU202-x). Variant of test_save_special_strings:  (tab, CRLF, quotes, format chars, nbsp, 600 chars): save 200 with 0 unexpected diffs and backup == original, or clean refusal with source untouched. Synthetic 2024 .rte; skipped when absent."""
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
SRC = os.path.expanduser('~/rvt-research/corpus/2024/42_Snowdon_Towers_Sample_HVAC.rvt')
from rvtballet import server, save
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
async def run():
    from aiohttp.test_utils import TestClient, TestServer
    vals = ['HRU202-x']
    done = 0
    pr0 = save._read_params(open(SRC, 'rb').read()); old = pr0[1365188]['params']['Mark']
    for i, v in enumerate(vals):
        d = os.path.join(_T, 'w%d' % i); os.makedirs(d); src = os.path.join(d, 'p.rvt'); shutil.copy(SRC, src); h0 = sha(src); md = os.path.join(_T, 'm%d' % i); os.makedirs(md)
        models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
        async with TestClient(TestServer(server.make_app(models)), timeout=__import__("aiohttp").ClientTimeout(total=3000)) as c:
            await c.get('/api/m/m/saveinfo')
            r = await c.post('/api/m/m/edit', json={'op': 'set_string', 'eid': 1365188, 'param': 'Mark', 'value': v, 'match': old}); t = await r.text()
            if r.status != 200: print(repr(v[:6]), 'edit refused', r.status, t[:80]); print(t); raise SystemExit('unexpected refusal')
            r = await c.post('/api/m/m/save', json={}); j = await r.json()
            print(repr(v[:6]), len(v), '->', r.status, j.get('code') or j.get('verify', {}).get('n_unexpected'), str(j.get('error'))[:400])
            if r.status == 200 and os.environ.get('T_KEEP'): shutil.copy(src, os.environ['T_KEEP'])
            if r.status == 200: assert j['verify']['n_unexpected'] == 0 and sha(src) != h0 and sha(j['backup']) == h0; done += 1
            else: assert sha(src) == h0, 'refused save changed the source'
    assert done == len(vals), done; print('OK', done)
if not os.path.exists(SRC) or not save.SaveSessions().available: print('skip')
else: asyncio.run(run())
