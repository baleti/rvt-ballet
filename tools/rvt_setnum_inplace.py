"""In-place SAVE! of ONE set_num edit (usage: FILE EID PARAM KIND VALUE KEEP_OUT) on a private copy; prints status, only-target-changed and restore==original; KEEP_OUT gets the saved file for a Revit VM open (c2x-rvtmatrix item 86)."""
import os, sys, asyncio, tempfile, json, shutil, hashlib, re
_T = tempfile.mkdtemp(dir=os.environ.get('TMPDIR')); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
os.environ['RVTBALLET_ALLOW_OVERWRITE'] = '1'; os.environ['RVTBALLET_SNAPSHOT_CACHE'] = '0'
json.dump({'rvt': {'2024': 'open', '2025': 'open', '2026': 'open'}}, open(_T + '/gate.json', 'w')); os.environ['SAVEGATE_GATE'] = _T + '/gate.json'
sys.path[:0] = [os.path.expanduser('~/src/savegate'), os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')]
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
async def run(orig, eid, param, kind, val, keep):
    from rvtballet import save, server
    from aiohttp.test_utils import TestClient, TestServer
    import aiohttp
    src = _T + '/p.rvt'; shutil.copy(orig, src); h0 = sha(src)
    md = tempfile.mkdtemp(dir=_T); models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
    val = int(val) if kind == 'Int' else float(val)
    async with TestClient(TestServer(server.make_app(models)), timeout=aiohttp.ClientTimeout(total=None)) as c:
        await c.get('/api/m/m/saveinfo')
        r = await c.post('/api/m/m/edit', json={'op': 'set_num', 'eid': int(eid), 'param': param, 'value': val, 'kind': kind}); print('edit', r.status, flush=True)
        if r.status != 200: print(await r.text()); return
        r = await c.post('/api/m/m/save', json={}); j = await r.json(); print('save', r.status, j.get('code', 'ok'), str(j.get('error', ''))[:200], flush=True)
        if r.status == 200:
            h1 = sha(src); print('changed', h1 != h0)
            if keep: shutil.copy(src, keep)
            rr = await c.post('/api/m/m/restore', json={'n': 0, 'confirm': True}); print('restore', rr.status, 'identical_to_original', sha(src) == h0)
asyncio.run(run(*sys.argv[1:7]))
