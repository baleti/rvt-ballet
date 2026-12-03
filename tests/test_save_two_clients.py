"""Two clients POST /save on the SAME model at the same moment (synthetic 2024 .rte): no 5xx crash, at least one 200, the saved file re-parses, a backup byte-equal to the original exists, no temp left. Skips without the sample."""
import os, sys, asyncio, tempfile, hashlib, shutil, json
os.environ.setdefault("RVTBALLET_ROOMBOUND_WITH_ROOMS", "1")  # c2x-rvtdiff 117: guards something other than the room rule (q91 refused the cols2 column move at setup)
os.environ.setdefault('RVTPLAT_MEM_GB', '9')
_T = tempfile.mkdtemp(); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
os.environ.setdefault('RVTBALLET_EDITSTORE', _T + '/es'); os.environ['RVTBALLET_ALLOW_OVERWRITE'] = '1'; os.environ['RVTBALLET_ALLOW_LAYOUT_CHANGE'] = '1'
json.dump({'rvt': {'2024': 'open'}}, open(_T + '/gate.json', 'w')); os.environ['SAVEGATE_GATE'] = _T + '/gate.json'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
RTE = os.path.expanduser('~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte')
from rvtballet import server, save
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
async def run():
    import aiohttp
    from aiohttp.test_utils import TestClient, TestServer
    src = os.path.join(_T, 'a.rvt'); shutil.copy(RTE, src); h0 = sha(src); md = os.path.join(_T, 'm'); os.makedirs(md)
    models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
    async with TestClient(TestServer(server.make_app(models)), timeout=aiohttp.ClientTimeout(total=None)) as c:
        await c.get('/api/m/m/saveinfo')
        r = await c.post('/api/m/m/edit', json={'op': 'move', 'eid': 301595, 'dx': 1.0}); assert r.status == 200, await r.text()
        rs = await asyncio.gather(c.post('/api/m/m/save', json={}), c.post('/api/m/m/save', json={}))
        st = [r.status for r in rs]; print('two concurrent saves', st, [(await r.text())[:80] for r in rs], flush=True)
        assert 200 in st and all(x in (200, 400, 409, 423) for x in st), st
    assert sha(src) != h0, 'no save landed'
    ss = save.SaveSessions(); ss.doc('chk', src)      # saved file must re-parse
    bl = save.backups(src); assert bl and any(sha(b['path']) == h0 for b in bl), 'no backup equal to the original'
    assert not [f for f in os.listdir(_T) if f.endswith(('.tmp', '.part', '.sgtmp'))]
    print('ok')
if not os.path.exists(RTE) or not save.SaveSessions().available: print('skip')
else: asyncio.run(run())
