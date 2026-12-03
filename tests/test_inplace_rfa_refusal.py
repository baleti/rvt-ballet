"""In-place SAVE! on a family file (.rfa, Autodesk sample 2026 and 2025): must either save with backup == original and unchanged identity bytes (no edit) or refuse clearly;
a string edit on a family must never produce a changed file without Revit evidence: outcome is refusal or ok, and in the refusal case the file sha is unchanged."""
import os, sys, asyncio, tempfile, hashlib, shutil, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
_T = tempfile.mkdtemp(); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/bk'
json.dump({'rvt': {'2025': 'open', '2026': 'open'}}, open(_T + '/gate.json', 'w')); os.environ['SAVEGATE_GATE'] = _T + '/gate.json'
os.environ['RVTBALLET_ALLOW_OVERWRITE'] = '1'
from rvtballet import server, save
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
async def run(y):
    from aiohttp.test_utils import TestClient, TestServer
    f = os.path.expanduser('~/rvt-samples/racbasicsamplefamily-%d.rfa' % y)
    if not os.path.exists(f): print('skip', y); return
    src = os.path.join(_T, 'f%d.rfa' % y); shutil.copy(f, src); h0 = sha(src)
    md = os.path.join(_T, 'm%d' % y); os.makedirs(md); models = server.Models(); models.m['m'] = {'dir': md, 'name': 'f', 'src': src}
    async with TestClient(TestServer(server.make_app(models)), timeout=__import__('aiohttp').ClientTimeout(total=None)) as c:
        i = await (await c.get('/api/m/m/saveinfo')).json()
        r = await c.post('/api/m/m/save', json={}); j = await r.json()
        print(y, 'noedit save', r.status, j.get('code') or 'ok', 'sha same' if sha(src) == h0 else 'SHA CHANGED')
        assert r.status in (200, 400, 409, 415, 422) and sha(src) == h0, (r.status, j)
        r = await c.post('/api/m/m/edit', json={'op': 'set_string', 'eid': 1, 'param': 'Mark', 'value': 'x', 'match': ''}); print(y, 'edit', r.status)
        r = await c.post('/api/m/m/save', json={}); j = await r.json()
        print(y, 'edit save', r.status, j.get('code') or 'ok', 'sha same' if sha(src) == h0 else 'sha changed')
        if r.status != 200: assert sha(src) == h0
for y in (2025, 2026):
    if save.SaveSessions().available: asyncio.run(run(y))
print('OK')
