"""IN-PLACE SAVE! (private copy) with a set_type_material edit: FILE EID TARGET. Prints edit/save status and whether the copy changed. c1x-rvttype item 63, Autodesk samples only."""
import asyncio, hashlib, json, os, shutil, sys, tempfile
_T = tempfile.mkdtemp(dir=os.environ.get('TMPDIR')); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
os.environ['RVTBALLET_ALLOW_OVERWRITE'] = '1'; os.environ['RVTBALLET_ENABLE_TYPEEID'] = '1'; os.environ['RVTBALLET_ENABLE_TYPEPARAM'] = '1'; os.environ['RVTBALLET_ENABLE_TYPEYESNO'] = '1'; os.environ['RVT_GEOM'] = '1'; os.environ['RVTBALLET_SNAPSHOT_CACHE'] = '0'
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
        e = await c.post('/api/m/m/edit', json=json.loads(sys.argv[2]), timeout=T); res['edit'] = e.status; res['ebody'] = (await e.text())[:200]
        r = await c.post('/api/m/m/save', json={}, timeout=T); res['save'] = r.status; res['body'] = (await r.text())[:300]
        res['identical'] = sha(src) == h0
        kd = os.environ.get('KEEP')
        if kd: os.makedirs(kd, exist_ok=True); shutil.copy(src, kd + '/moved.rvt'); shutil.copy(orig, kd + '/orig.rvt'); json.dump(json.loads(await r.text()) if r.status == 200 else {}, open(kd + '/save.json', 'w'))
    print(res, 'MOVED-FILE-DIFFERS' if not res['identical'] else 'UNCHANGED')
asyncio.run(run(sys.argv[1]))
