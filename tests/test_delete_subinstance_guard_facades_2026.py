"""c6x-rvtwrite item 161: deleting a FamilyInstance that owns nested sub-instances (FamilyInstance.m_superInstanceId children; Autodesk Snowdon Facades 2026 window 593281 -> 593282) must be refused at EDIT time (400, original untouched), while the plain hosted window 593207 is still accepted at edit. Edit-only, no save (about 2 min). Without the guard 593281 returned 200 and the save failed 422 only after ~30 min."""
import os, sys, asyncio, tempfile, json, shutil, hashlib, glob
_T = tempfile.mkdtemp(dir=os.environ.get('TMPDIR')); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
os.environ['RVTBALLET_ALLOW_OVERWRITE'] = '1'; os.environ['RVTBALLET_SNAPSHOT_CACHE'] = '0'; os.environ['RVTBALLET_ENABLE_DELETE'] = '1'
json.dump({'rvt': {'2026': 'open'}}, open(_T + '/gate.json', 'w')); os.environ['SAVEGATE_GATE'] = _T + '/gate.json'
sys.path[:0] = [os.path.expanduser('~/src/savegate'), os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')]
_G = glob.glob(os.path.expanduser('~/rvt-research/corpus/2026/*Facades*.rvt')); ORIG = _G[0] if _G else '/nonexistent'
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
async def run():
    from rvtballet import server
    from aiohttp.test_utils import TestClient, TestServer
    src = _T + '/p.rvt'; shutil.copy(ORIG, src); h0 = sha(src)
    md = tempfile.mkdtemp(dir=_T); models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
    async with TestClient(TestServer(server.make_app(models))) as c:
        await c.get('/api/m/m/saveinfo')
        r = await c.post('/api/m/m/edit', json={'op': 'delete', 'eid': 593281}); t = await r.text()
        assert r.status == 400 and 'nested sub-instance' in t, (r.status, t[:200])
        r = await c.post('/api/m/m/edit', json={'op': 'delete', 'eid': 593207}); t2 = await r.text(); assert r.status == 200 or (r.status == 400 and 'infill/inserts' in t2), (r.status, t2[:200])      # c7x-opusmoves 2026-11-29: the newer infill-wall guard refuses it (walls 593193/593206 list it as an insert); a clean refusal, the sub-instance guard above is what this test pins
    assert sha(src) == h0, 'edit-only test changed the original'
    print('OK: 593281 refused (sub-instance), 593207 accepted or refused by the infill guard, original untouched')
if not os.path.exists(ORIG): print('skip'); sys.exit(0)
asyncio.run(run())
