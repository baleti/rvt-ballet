"""c1x-rvtmatrix: source with trailing bytes: refused cleanly or edit read back exactly (was: string-value edge cases through edit -> SAVE AS -> reread: each value must either be refused (nothing written) or be read back EXACTLY, with only that parameter changed (encodings, lengths, non-BMP, controls)."""
import atexit, shutil as _sh, tempfile as _tf
_made = []
_mkd0 = _tf.mkdtemp
def _mkd(*a, **k):
    d = _mkd0(*a, **k); _made.append(d); return d
_tf.mkdtemp = _mkd; atexit.register(lambda: [_sh.rmtree(d, ignore_errors=True) for d in _made])
import os, sys, asyncio, tempfile, hashlib, shutil
_T = tempfile.mkdtemp(dir=os.environ.get('TMPDIR')); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_SNAPSHOT_CACHE'] = _T + '/snap'
if os.environ.get('STR_FILE'): os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
for p in (os.path.expanduser('~/rvt-research'), os.path.expanduser('~/rvt-research/write-lab')): sys.path.insert(0, p)
RTE = os.environ.get('STR_FILE') or os.path.expanduser('~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte'); MAT = 24
from rvtballet import server, save
import rvt_params
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
VALS = ['x', 'a b', '  lead and trail  ', 'x' * 4096, 'Ünïcödé', '日本語テキスト', 'emoji \U0001F600 non-BMP', 'é combining', 'שלום RTL', 'tab\there', 'line\nbreak', 'cr\rlf', 'quote " and \' and \\', '<xml>&amp;</xml>', ' nbsp', '​zwsp', 'a' * 255, 'a' * 256, 'a' * 1000]
async def run():
    from aiohttp.test_utils import TestClient, TestServer
    src = os.path.join(_T, 'a.rvt'); shutil.copy(RTE, src)
    with open(src, 'ab') as f: f.write(b'TRAILING-GARBAGE-0123456789' * 3)     # bytes after the last container member
    h0 = sha(src); md = os.path.join(_T, 'm'); os.makedirs(md); models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
    g = lambda x: x.get('params', x)
    try: pr = rvt_params.params(src)
    except Exception as e: print('source refused by reader:', type(e).__name__); return
    a = g(pr[MAT]); name = next(n for n, v in a.items() if v == '' and '|' not in n)
    async with TestClient(TestServer(server.make_app(models))) as c:
        await c.get('/api/m/m/saveinfo')
        r = await c.post('/api/m/m/edit', json={'op': 'set_string', 'eid': MAT, 'value': 'tg', 'match': ''})
        if r.status != 200: print('edit refused', r.status); assert sha(src) == h0; return
        d = os.path.join(_T, 'o.rvt'); r = await c.post('/api/m/m/saveas', json={'dest': d}); j = await r.json()
        if r.status != 200: print('save refused', j.get('code')); assert not os.path.exists(d); assert sha(src) == h0; return
        po = rvt_params.params(d); b = g(po[MAT]); ch = {x for x in set(a) | set(b) if a.get(x) != b.get(x)}
        assert ch == {name} and b[name] == 'tg', ch; assert all(g(po[e]) == g(pr[e]) for e in pr if e != MAT); assert sha(src) == h0
        print('trailing garbage: accepted, edit read back exactly, source unchanged, output keeps appended tail (known: dropped, non-container bytes):', open(d, 'rb').read().endswith(b'0123456789'))
if not os.path.exists(RTE) or not save.SaveSessions().available: print('skip')
else: asyncio.run(run())
