"""after an in-place SAVE! (string edit) the file must still answer cold `rvt-ballet counts` with exit 0, no gzip CRC WARNING and identical element counts (the reader tolerates less than Revit, so this is a floor, not the VM judge)."""
import atexit, shutil as _sh, tempfile as _tf
_made = []
_mkd0 = _tf.mkdtemp
def _mkd(*a, **k):
    d = _mkd0(*a, **k); _made.append(d); return d
_tf.mkdtemp = _mkd; atexit.register(lambda: [_sh.rmtree(d, ignore_errors=True) for d in _made])
import subprocess, os, sys, asyncio, tempfile, shutil, json, hashlib
_T = tempfile.mkdtemp(); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
os.environ['RVTBALLET_ALLOW_OVERWRITE'] = '1'; json.dump({'rvt': {'2024': 'open'}}, open(_T + '/gate.json', 'w')); os.environ['SAVEGATE_GATE'] = _T + '/gate.json'
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, HERE)
RTE = os.path.expanduser('~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte')
from rvtballet import server, save
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
def cold(p):
    r = subprocess.run(['rvt-ballet', 'counts', p, '--json'], capture_output=True, text=True, timeout=600)
    return r.returncode, r.stdout, r.stderr
async def run():
    from aiohttp.test_utils import TestClient, TestServer
    sd = os.path.join(_T, 'sd'); os.makedirs(sd); src = os.path.join(sd, 'a.rvt'); shutil.copy(RTE, src); h0 = sha(src); md = os.path.join(_T, 'm'); os.makedirs(md)
    c0 = cold(src); assert c0[0] == 0 and 'WARNING' not in c0[2], c0[2][:200]
    models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
    async with TestClient(TestServer(server.make_app(models))) as c:
        await c.get('/api/m/m/saveinfo'); r = await c.post('/api/m/m/edit', json={'op': 'set_string', 'eid': 281147, 'param': 'Comments', 'value': 'cold'}); assert r.status == 200, await r.text()
        r = await c.post('/api/m/m/save', json={'confirm': True}); j = await r.json(); assert r.status == 200 and sha(src) != h0, (r.status, j)
    c1 = cold(src)
    assert c1[0] == 0 and 'WARNING' not in c1[2], ('cold query of the saved file', c1[0], c1[2][:300])
    assert c1[1] == c0[1], 'element counts changed by a string edit'
    print('cold query after in-place SAVE! OK: exit 0, no CRC warning, counts identical')
if not os.path.exists(RTE) or not save.SaveSessions().available or not shutil.which('rvt-ballet'): print('skip')
else: asyncio.run(run())
