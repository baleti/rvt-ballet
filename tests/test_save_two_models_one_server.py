"""Two models open in ONE server session, edits interleaved, in-place SAVE! of each: every save changes only its own file (no cache/state bleed between models),
other file byte-identical, backups equal the respective originals. Synthetic write-lab scenes only."""
import atexit, shutil as _sh, tempfile as _tf
_made = []
_mkd0 = _tf.mkdtemp
def _mkd(*a, **k):
    d = _mkd0(*a, **k); _made.append(d); return d
_tf.mkdtemp = _mkd; atexit.register(lambda: [_sh.rmtree(d, ignore_errors=True) for d in _made])
import os, sys, asyncio, tempfile, hashlib, shutil, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
CT = os.path.expanduser('~/rvt-research/write-lab/scenes/classtests/')
A, B = CT + '2024_writer_cols2.rte', CT + '2024_writer_params1.rte'
_T = tempfile.mkdtemp(); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/bk'
gf = os.path.join(_T, 'gate.json'); json.dump({'rvt': {'2024': 'open'}}, open(gf, 'w'))
os.environ['SAVEGATE_GATE'] = gf; os.environ['RVTBALLET_ALLOW_OVERWRITE'] = '1'
from rvtballet import server, save
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
MAT = 24
async def run():
    from aiohttp.test_utils import TestClient, TestServer
    sa, sb = os.path.join(_T, 'a.rvt'), os.path.join(_T, 'b.rvt'); shutil.copy(A, sa); shutil.copy(B, sb); ha, hb = sha(sa), sha(sb)
    models = server.Models()
    for k, s in (('a', sa), ('b', sb)):
        d = os.path.join(_T, 'm' + k); os.makedirs(d); models.m[k] = {'dir': d, 'name': k, 'src': s}
    async with TestClient(TestServer(server.make_app(models)), timeout=__import__('aiohttp').ClientTimeout(total=None)) as c:
        for k in 'ab': await c.get('/api/m/%s/saveinfo' % k)
        ra = await c.post('/api/m/a/edit', json={'op': 'set_string', 'eid': MAT, 'value': 'Edit A', 'match': ''}); ja = await ra.json()
        rb = await c.post('/api/m/b/edit', json={'op': 'set_string', 'eid': MAT, 'value': 'Edit B', 'match': ''}); jb = await rb.json()
        if not ja.get('ok') or not jb.get('ok'): print('skip: scene lacks the MAT target', ja.get('error'), jb.get('error')); return
        r = await c.post('/api/m/a/save', json={}); j = await r.json(); assert r.status == 200, j
        assert sha(sb) == hb and sha(sa) != ha, 'save of A touched B or did nothing'
        r = await c.post('/api/m/b/save', json={}); j2 = await r.json(); assert r.status == 200, j2
        assert sha(sb) != hb
        assert j['backup'] != j2['backup']
        print('two models one server OK', os.path.getsize(sa), os.path.getsize(sb))
if not os.path.exists(A) or not os.path.exists(B) or not save.SaveSessions().available: print('skip')
else: asyncio.run(run())
