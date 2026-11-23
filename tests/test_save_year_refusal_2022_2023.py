"""c1x-rvtsave item 448: in-place SAVE! of a Revit 2022 / 2023 Autodesk sample (years the gate does not open for in-place) must never answer 200 and must leave the source byte-identical, whatever the stage (edit or save) that refuses. Skipped when samples are absent."""
import os, sys, asyncio, tempfile, hashlib, shutil, json, atexit
_T = tempfile.mkdtemp(); atexit.register(lambda: shutil.rmtree(_T, ignore_errors=True))
os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
os.environ['RVTBALLET_ALLOW_OVERWRITE'] = '1'; json.dump({'rvt': {'2024': 'open'}}, open(_T + '/gate.json', 'w')); os.environ['SAVEGATE_GATE'] = _T + '/gate.json'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtballet import server, save
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
C = os.path.expanduser('~/rvt-research/corpus')
SRCS = [(C + '/2022/30_rst_basic_sample_project.rvt', 647908, 'S-3.3'), (C + '/2023/36_rst_basic_sample_project.rvt', 493612, 'W-3.9')]
SRCS = [x for x in SRCS if os.environ.get('T448_YEAR', '') in x[0]]
async def run():
    from aiohttp.test_utils import TestClient, TestServer
    n = 0
    for i, (s, eid, old) in enumerate(SRCS):
        if not os.path.exists(s): continue
        d = os.path.join(_T, 'w%d' % i); os.makedirs(d); src = d + '/p.rvt'; shutil.copy(s, src); h0 = sha(src); md = os.path.join(_T, 'm%d' % i); os.makedirs(md)
        models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
        async with TestClient(TestServer(server.make_app(models))) as c:
            await c.get('/api/m/m/saveinfo')
            r = await c.post('/api/m/m/edit', json={'op': 'set_string', 'eid': eid, 'param': 'Mark', 'value': 'X', 'match': old}); t = await r.text(); st = r.status
            if st == 200:
                r = await c.post('/api/m/m/save', json={}); t = await r.text(); st = r.status
            print(os.path.basename(s), '->', st, t[:400].replace('\n', ' '))
            assert st != 200, 'unsupported year saved in place'
        assert sha(src) == h0, 'refusal changed the source'; n += 1
    print('OK', n)
if not save.SaveSessions().available: print('skip')
else: asyncio.run(run())
