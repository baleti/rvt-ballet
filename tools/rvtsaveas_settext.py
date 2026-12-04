"""c2x-rvtquery 2026-12-04 (item 101): set_text through SAVE AS (not in place) on a private copy of an Autodesk sample. usage: FILE EID TEXT DEST.rvt. Prints edit/saveas status; the source is never written; DEST is kept for the Revit VM judge."""
import os, sys, shutil, tempfile, asyncio, hashlib
T = tempfile.mkdtemp(dir=os.environ.get('TMPDIR')); os.environ.update(SAVEGATE_JOURNAL=T + '/j', SAVEGATE_CACHE=T + '/c', RVTBALLET_SNAPSHOT_CACHE='0', RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_TEXTCONTENT='1')
sys.path[:0] = [os.path.expanduser('~/src/savegate'), os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')]
from rvtballet import server
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()[:8]
async def run(orig, eid, text, dest):
    from aiohttp.test_utils import TestClient, TestServer
    import aiohttp
    src = T + '/src.rvt'; shutil.copy(orig, src); h0 = sha(src); md = T + '/m'; os.makedirs(md)
    models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
    async with TestClient(TestServer(server.make_app(models))) as c:
        await c.get('/api/m/m/saveinfo')
        r = await c.post('/api/m/m/edit', json={'op': 'set_text', 'eid': int(eid), 'value': text}); print('edit', r.status, (await r.text())[:200] if r.status != 200 else '')
        if r.status != 200: return
        r = await c.post('/api/m/m/saveas', json={'dest': dest}, timeout=aiohttp.ClientTimeout(total=None)); print('saveas', r.status, (await r.text())[:300])
    print('src unchanged', sha(src) == h0, 'dest exists', os.path.exists(dest), 'dest sha', sha(dest) if os.path.exists(dest) else None)
asyncio.run(run(*sys.argv[1:5])); shutil.rmtree(T, ignore_errors=True)
