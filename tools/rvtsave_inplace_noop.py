"""IN-PLACE SAVE! with NO edit on a private copy of a real .rvt: the save must either refuse cleanly or leave bytes identical. usage: rvtsave_inplace_noop.py FILE"""
import asyncio, hashlib, json, os, shutil, sys, tempfile
_T = tempfile.mkdtemp(dir=os.environ.get('TMPDIR')); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
os.environ['RVTBALLET_ALLOW_OVERWRITE'] = '1'; os.environ['RVTBALLET_SNAPSHOT_CACHE'] = '0'
json.dump({'rvt': {'2024': 'open', '2025': 'open', '2026': 'open'}}, open(_T + '/gate.json', 'w')); os.environ['SAVEGATE_GATE'] = _T + '/gate.json'
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
async def run(orig):
    from rvtballet import server
    from aiohttp.test_utils import TestClient, TestServer
    import aiohttp
    src = _T + '/p.rvt'; shutil.copy(orig, src); h0 = sha(src)
    md = tempfile.mkdtemp(dir=_T); models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
    T = aiohttp.ClientTimeout(total=None); res = {}
    async with TestClient(TestServer(server.make_app(models))) as c:
        await c.get('/api/m/m/saveinfo', timeout=T)
        r = await c.post('/api/m/m/save', json={}, timeout=T); res['save'] = r.status; res['body'] = (await r.text())[:300]
        res['identical'] = sha(src) == h0
    print(res, 'OK' if res['identical'] else 'CHECK')
asyncio.run(run(sys.argv[1]))
