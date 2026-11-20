"""c6x-rvtmatrix queue (item 'large MEP instance move refused when dependents change'): edit-only probe on the Autodesk 2024 HVAC sample.
Tries move +1 ft on up to 3 RbsDuctCurve and 3 FamilyInstance ids; prints status and message only; asserts the original file is untouched. Not a PASS by itself (see ledger rules)."""
import os, sys, asyncio, tempfile, json, shutil, hashlib, glob
_T = tempfile.mkdtemp(dir=os.environ.get('TMPDIR')); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
os.environ['RVTBALLET_ALLOW_OVERWRITE'] = '1'; os.environ['RVTBALLET_SNAPSHOT_CACHE'] = '0'
json.dump({'rvt': {'2024': 'open'}}, open(_T + '/gate.json', 'w')); os.environ['SAVEGATE_GATE'] = _T + '/gate.json'
for p in (os.path.expanduser('~/rvt-research'), os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/src/savegate'), os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')): sys.path.insert(0, p)
_G = glob.glob(os.path.expanduser('~/rvt-research/corpus/2024/*HVAC*.rvt')); ORIG = _G[0] if _G else '/nonexistent'
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
async def run():
    from rvtballet import server
    import rvt_geometry as G
    from aiohttp.test_utils import TestClient, TestServer
    import aiohttp; TO = aiohttp.ClientTimeout(total=3000)
    src = _T + '/p.rvt'; shutil.copy(ORIG, src); h0 = sha(src)
    ix = G.file_geometry_index(src)
    md = tempfile.mkdtemp(dir=_T); models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
    async with TestClient(TestServer(server.make_app(models))) as c:
        await c.get('/api/m/m/saveinfo', timeout=TO)
        for cls in ('RbsDuctCurve', 'FamilyInstance'):
            ids = [e for e, v in ix.items() if str(v) == cls][:3]
            print(cls, 'count-sample', len(ids))
            for eid in ids:
                r = await c.post('/api/m/m/edit', json={'op': 'move', 'eid': eid, 'dx': 1.0, 'dy': 0.0, 'dz': 0.0}, timeout=TO); print('MOVE', cls, r.status, (await r.text())[:200].replace('\n', ' '))
    assert sha(src) == h0, 'edit-only test changed the original'
    print('probe done, original untouched')
if not os.path.exists(ORIG): print('skip'); sys.exit(0)
asyncio.run(run())
