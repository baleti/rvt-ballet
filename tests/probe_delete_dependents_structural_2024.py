"""c6x-rvtmatrix queue 8 probe (edit-only, Autodesk 2024 Structural): delete Level/Grid/Viewport/RoomTag, print status. Based on item 161: deleting a FamilyInstance that owns nested sub-instances (FamilyInstance.m_superInstanceId children; Autodesk Snowdon Facades 2026 window 593281 -> 593282) must be refused at EDIT time (400, original untouched), while the plain hosted window 593207 is still accepted at edit. Edit-only, no save (about 2 min). Without the guard 593281 returned 200 and the save failed 422 only after ~30 min."""
import os, sys, asyncio, tempfile, json, shutil, hashlib, glob
_T = tempfile.mkdtemp(dir=os.environ.get('TMPDIR')); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
os.environ['RVTBALLET_ALLOW_OVERWRITE'] = '1'; os.environ['RVTBALLET_SNAPSHOT_CACHE'] = '0'; os.environ['RVTBALLET_ENABLE_DELETE'] = '1'
json.dump({'rvt': {'2024': 'open'}}, open(_T + '/gate.json', 'w')); os.environ['SAVEGATE_GATE'] = _T + '/gate.json'
sys.path[:0] = [os.path.expanduser('~/src/savegate'), os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')]
_G = glob.glob(os.path.expanduser('~/rvt-research/corpus/2024/*Structural*.rvt')); ORIG = _G[0] if _G else '/nonexistent'
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
async def run():
    from rvtballet import server
    from aiohttp.test_utils import TestClient, TestServer
    src = _T + '/p.rvt'; shutil.copy(ORIG, src); h0 = sha(src)
    md = tempfile.mkdtemp(dir=_T); models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
    async with TestClient(TestServer(server.make_app(models))) as c:
        await c.get('/api/m/m/saveinfo')
        for cls, eid in (('Level', 329), ('Grid', 578141), ('Viewport', 250), ('RoomTag', 583144)):
            r = await c.post('/api/m/m/edit', json={'op': 'delete', 'eid': eid}); t = (await r.text())[:160].replace('\n', ' ')
            print('DELETE', cls, eid, r.status, t)
    assert sha(src) == h0, 'edit-only test changed the original'
    print('probe done, original untouched')
if not os.path.exists(ORIG): print('skip'); sys.exit(0)
asyncio.run(run())
