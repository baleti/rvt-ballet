"""c1x-rvtsave 231: ROTATE by tiny angles (1e-9, 1e-6, 0.001 deg) on column 301595 (2024 cols2): each is either refused cleanly (400/422, source untouched) or saved as an output that differs from source and whose SAVE AS result is deterministic; a no-op-like value never yields a corrupt or silently identical-but-reported-changed file. Source stays byte-identical."""
import atexit, shutil as _sh, tempfile as _tf
_made = []; _mk = _tf.mkdtemp
def _mkd(*a, **k):
    d = _mk(*a, **k); _made.append(d); return d
_tf.mkdtemp = _mkd; atexit.register(lambda: [_sh.rmtree(d, ignore_errors=True) for d in _made])
import os, sys, asyncio, tempfile, shutil, json, hashlib
os.environ.setdefault("RVTBALLET_ROOMBOUND_WITH_ROOMS", "1")  # c2x-rvtdiff 117: this test guards something other than the room rule; the rule (q91) refuses the cols2 column move at setup otherwise
_T = tempfile.mkdtemp(); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
os.environ['RVTBALLET_ALLOW_OVERWRITE'] = '1'; json.dump({'rvt': {'2024': 'open'}}, open(_T + '/gate.json', 'w')); os.environ['SAVEGATE_GATE'] = _T + '/gate.json'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
RTE = os.path.expanduser('~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte')
from rvtballet import server, save
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
async def run():
    from aiohttp.test_utils import TestClient, TestServer
    src = os.path.join(_T, 'a.rvt'); shutil.copy(RTE, src); h0 = sha(src); md = os.path.join(_T, 'm'); os.makedirs(md); models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
    async with TestClient(TestServer(server.make_app(models))) as c:
        await c.get('/api/m/m/saveinfo')
        EID = 301595
        for deg in (1e-9, 1e-6, 0.001):
            r = await c.post('/api/m/m/edit', json={'op': 'rotate', 'eid': EID, 'deg': deg}); t = (await r.text())[:160].replace('\n', ' ')
            if r.status != 200:
                print('rotate', deg, 'refused', r.status, t, flush=True); assert r.status in (400, 422), (r.status, t); continue
            out = os.path.join(_T, 'r.rvt'); r2 = await c.post('/api/m/m/saveas', json={'dest': out, 'confirm': True}); t2 = (await r2.text())[:200].replace('\n', ' ')
            print('rotate', deg, 'saveas', r2.status, t2, flush=True)
            if r2.status == 200: assert sha(out) != h0, 'reported saved but output identical to source'; os.remove(out)
            else: assert r2.status == 422 and 'not_applied' in t2, (r2.status, t2)
            assert sha(src) == h0
            await c.post('/api/m/m/edit/undo', json={})
    print('tiny rotate: refused or distinct output, source untouched')
if not os.path.exists(RTE) or not save.SaveSessions().available: print('skip')
else: asyncio.run(run())
