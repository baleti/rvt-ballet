"""in-place save where the source lives on another file system (/dev/shm tmpfs) than the journal/cache/temp dirs: must be accepted or cleanly refused, source never half-written, no leftovers in the source dir."""
import atexit, shutil as _sh, tempfile as _tf
_made = []
_mkd0 = _tf.mkdtemp
def _mkd(*a, **k):
    d = _mkd0(*a, **k); _made.append(d); return d
_tf.mkdtemp = _mkd; atexit.register(lambda: [_sh.rmtree(d, ignore_errors=True) for d in _made])
import os, sys, asyncio, tempfile, shutil, json, hashlib
_T = tempfile.mkdtemp(); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
os.environ['RVTBALLET_ALLOW_OVERWRITE'] = '1'; json.dump({'rvt': {'2024': 'open'}}, open(_T + '/gate.json', 'w')); os.environ['SAVEGATE_GATE'] = _T + '/gate.json'
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, HERE)
RTE = os.path.expanduser('~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte')
from rvtballet import server, save
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
async def run():
    from aiohttp.test_utils import TestClient, TestServer
    shm = tempfile.mkdtemp(dir='/dev/shm'); _made.append(shm)
    assert os.stat(shm).st_dev != os.stat(_T).st_dev, 'need two file systems'
    src = os.path.join(shm, 'a.rvt'); shutil.copy(RTE, src); h0 = sha(src); md = os.path.join(_T, 'm'); os.makedirs(md); models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
    async with TestClient(TestServer(server.make_app(models))) as c:
        await c.get('/api/m/m/saveinfo'); r = await c.post('/api/m/m/edit', json={'op': 'set_string', 'eid': 281147, 'param': 'Comments', 'value': 'xfs'}); assert r.status == 200, await r.text()
        r = await c.post('/api/m/m/save', json={'confirm': True}); j = await r.json()
        left = [f for f in os.listdir(shm) if f not in ('a.rvt', '.savegate')]
        if r.status == 200: assert sha(src) != h0 and not left, (j, left)
        else: assert r.status != 500 and sha(src) == h0 and not left, (r.status, j, left)
        print('cross-fs save', r.status, j.get('code'), 'leftovers', left)
if not os.path.exists(RTE) or not save.SaveSessions().available or not os.path.isdir('/dev/shm'): print('skip')
else: asyncio.run(run())
