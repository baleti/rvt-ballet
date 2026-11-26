"""c6x-rvtread 434: three SAVE AS generations in a row (each generation is opened as the source of the next and gets its own Level 5877 rename): every generation passes the gate, reads back its own name, the previous generations stay untouched, and the other records stay equal to the original. Autodesk 2024 Construction template, product HTTP path, no Revit."""
import atexit, shutil as _sh, tempfile as _tf
_made = []
_mkd0 = _tf.mkdtemp
def _mkd(*a, **k):
    d = _mkd0(*a, **k); _made.append(d); return d
_tf.mkdtemp = _mkd; atexit.register(lambda: [_sh.rmtree(d, ignore_errors=True) for d in _made])
import os, sys, asyncio, tempfile, hashlib, shutil, json
_T = tempfile.mkdtemp(); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
json.dump({'rvt': {'2024': 'open'}}, open(_T + '/gate.json', 'w')); os.environ['SAVEGATE_GATE'] = _T + '/gate.json'
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, HERE)
sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]
SRC = os.path.expanduser('~/rvtfix/corpus/2024/71_Construction-DefaultMetric.rte')
if not os.path.exists(SRC): SRC = os.path.expanduser('~/rvt-research/corpus/2024/71_Construction-DefaultMetric.rte')
from rvtballet import server, save
import rvt_entities
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
def recs(p): return rvt_entities.extract(p, want_all=True)['recs']
async def run():
    from aiohttp.test_utils import TestClient, TestServer
    orig = recs(SRC); old = orig[(5877, 'Level')]['fields']['m_text']
    cur, name, gens, hashes = os.path.join(_T, 'g0.rte'), old, [], []
    shutil.copy(SRC, cur)
    for n in (1, 2, 3):
        md = os.path.join(_T, 'm%d' % n); os.makedirs(md); models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': cur}
        new = 'Gen%d' % n; out = os.path.join(_T, 'g%d.rte' % n); h = sha(cur)
        async with TestClient(TestServer(server.make_app(models))) as c:
            await c.get('/api/m/m/saveinfo')
            r = await c.post('/api/m/m/edit', json={'op': 'set_string', 'eid': 5877, 'field': 'DatumPlane.m_text', 'value': new, 'match': name}); assert r.status == 200, await r.text()
            r = await c.post('/api/m/m/saveas', json={'dest': out}); j = await r.json(); assert r.status == 200, j
            assert not j['verify']['unexpected'], j['verify']['unexpected']
        assert sha(cur) == h, 'source of generation %d changed' % n
        gens.append(out); hashes.append(sha(out)); cur, name = out, new
    for n, g in enumerate(gens, 1):
        assert sha(g) == hashes[n - 1], 'generation %d changed after later saves' % n
        r = recs(g); assert r[(5877, 'Level')]['fields']['m_text'] == 'Gen%d' % n, (n, r[(5877, 'Level')]['fields']['m_text'])
        diff = [k for k in orig if k in r and r[k]['fields'] != orig[k]['fields']]; assert diff == [(5877, 'Level')], (n, diff[:5])
        assert len(r) == len(orig)
    print('OK 3 SAVE AS generations, each differs from the original in Level 5877 only')
def test_generations():
    import pytest
    if not os.path.exists(SRC) or not save.SaveSessions().available: pytest.skip('source or savegate missing')
    asyncio.run(run())
if __name__ == '__main__': test_generations()
