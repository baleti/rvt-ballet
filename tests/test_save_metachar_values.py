"""In-place SAVE of Comments values with format/path/markup metacharacters (%s {0} ../x <b> $(id) backtick), synthetic 2024 scene; value must read back unchanged.
Never damage: either a clean refusal with the source byte-identical, or a complete save with a backup equal to the original. Mode of the file preserved."""
import atexit, shutil as _sh, tempfile as _tf
_made = []
_mkd0 = _tf.mkdtemp
def _mkd(*a, **k):
    d = _mkd0(*a, **k); _made.append(d); return d
_tf.mkdtemp = _mkd; atexit.register(lambda: [_sh.rmtree(d, ignore_errors=True) for d in _made])
import os, sys, asyncio, tempfile, hashlib, shutil, json, glob
_T = tempfile.mkdtemp(); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
os.environ['RVTBALLET_ALLOW_OVERWRITE'] = '1'; json.dump({'rvt': {'*': 'open'}}, open(_T + '/gate.json', 'w')); os.environ['SAVEGATE_GATE'] = _T + '/gate.json'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
RTE = os.path.expanduser('~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte')
from rvtballet import server, save
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
async def one(name, mode, val='ro'):
    from aiohttp.test_utils import TestClient, TestServer
    d = os.path.join(_T, name.replace('.', '_')); os.makedirs(d); src = os.path.join(d, name); shutil.copy(RTE, src); os.chmod(src, mode); h0 = sha(src); md = os.path.join(d, 'm'); os.makedirs(md)
    models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
    async with TestClient(TestServer(server.make_app(models))) as c:
        await c.get('/api/m/m/saveinfo')
        r = await c.post('/api/m/m/edit', json={'op': 'set_string', 'eid': 281147, 'param': 'Comments', 'value': val}); assert r.status == 200, await r.text()
        r = await c.post('/api/m/m/save', json={'confirm': True}); j = await r.json()
    now = sha(src); st = os.stat(src).st_mode & 0o777
    if r.status == 200 and now != h0:
        bk = j.get('backup'); assert bk and os.path.isfile(bk) and sha(bk) == h0, ('saved but no backup equal to original', name)
        assert st == mode, ('mode changed', oct(st), oct(mode))
        return 'saved+backup'
    assert now == h0, ('refused but source changed', name, r.status, j)
    return 'refused %s' % j.get('code')
async def run():
    for n, m, v in ((n, 0o644, v) for n, v in (('m1.rvt', '%s%d {0} {x}'), ('m2.rvt', '../../etc/x'), ('m3.rvt', '<b>&amp;</b> $(id) `id`'), ('m4.rvt', '\\n\\x00 C:\\\\x'))):
        print(n, oct(m), '->', await one(n, m, v))
    print('save metachar values OK')
if not os.path.exists(RTE) or not save.SaveSessions().available: print('skip')
else: asyncio.run(run())
