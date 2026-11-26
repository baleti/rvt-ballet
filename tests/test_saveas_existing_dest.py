"""c6x-rvtread 425b: SAVE AS onto a destination that already exists (junk file, then a previous SAVE AS output): either refused with the destination untouched, or replaced atomically with a valid file; never a partial/mixed file and the source never changes. Autodesk 2024 Construction template, no Revit needed."""
import atexit, shutil as _sh, tempfile as _tf
_made = []
_mkd0 = _tf.mkdtemp
def _mkd(*a, **k):
    d = _mkd0(*a, **k); _made.append(d); return d
_tf.mkdtemp = _mkd; atexit.register(lambda: [_sh.rmtree(d, ignore_errors=True) for d in _made])
import os, sys, asyncio, tempfile, hashlib, shutil, json
_T = tempfile.mkdtemp(); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'
json.dump({'rvt': {'2024': 'open'}}, open(_T + '/gate.json', 'w')); os.environ['SAVEGATE_GATE'] = _T + '/gate.json'
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, HERE)
SRC = os.path.expanduser('~/rvtfix/corpus/2024/71_Construction-DefaultMetric.rte')
if not os.path.exists(SRC): SRC = os.path.expanduser('~/rvt-research/corpus/2024/71_Construction-DefaultMetric.rte')
from rvtballet import server, save
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
async def run():
    from aiohttp.test_utils import TestClient, TestServer
    src = os.path.join(_T, 'src.rte'); shutil.copy(SRC, src); h0 = sha(src); md = os.path.join(_T, 'm'); os.makedirs(md)
    models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
    out = os.path.join(_T, 'o.rte'); open(out, 'wb').write(b'JUNK' * 1000); junk = sha(out)
    res = []
    async with TestClient(TestServer(server.make_app(models))) as c:
        await c.get('/api/m/m/saveinfo')
        for n in (1, 2):
            r = await c.post('/api/m/m/saveas', json={'dest': out}); j = await r.json(); res.append((r.status, j.get('code')))
            assert sha(src) == h0, 'source changed'
            if r.status == 200: assert sha(out) == h0, 'saved file differs from the (unedited) source'
            else: assert sha(out) in (junk, h0), 'refused SAVE AS altered the destination'
    leftovers = [f for f in os.listdir(_T) if f.endswith(('.tmp', '.part'))]; assert not leftovers, leftovers
    print('SAVE AS onto existing dest:', res, 'final dest is', 'source copy' if sha(out) == h0 else 'junk (untouched)')
def test_existing_dest():
    import pytest
    if not os.path.exists(SRC) or not save.SaveSessions().available: pytest.skip('source or savegate missing')
    asyncio.run(run())
if __name__ == '__main__': test_existing_dest()
