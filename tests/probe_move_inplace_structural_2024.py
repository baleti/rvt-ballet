"""c1x-rvtsave 458 (variant of the c6x-rvtmatrix SAVE AS probe, in-place SAVE with T_KEEP): SAVE AS of a +1 ft move of one MEP FamilyInstance on the Autodesk 2024 HVAC sample (private copy, gate opened in a temp file only).
Prints the saveas status + gate verdict text; asserts the original is untouched. Judge for a PASS is still the Revit VM open (not done here)."""
import os, sys, asyncio, tempfile, json, shutil, hashlib, glob
_T = tempfile.mkdtemp(dir=os.environ.get('TMPDIR')); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
os.environ['RVTBALLET_SNAPSHOT_CACHE'] = '0'; os.environ['RVTBALLET_ALLOW_OVERWRITE'] = '1'
json.dump({'rvt': {'2024': 'open'}}, open(_T + '/gate.json', 'w')); os.environ['SAVEGATE_GATE'] = _T + '/gate.json'
for p in (os.path.expanduser('~/rvt-research'), os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/src/savegate'), os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')): sys.path.insert(0, p)
_G = glob.glob(os.path.expanduser('~/rvt-research/corpus/2024/*Structural.rvt')); ORIG = _G[0] if _G else '/nonexistent'
EID = int(sys.argv[1]) if len(sys.argv) > 1 else 1365188
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
async def run():
    from rvtballet import server
    import aiohttp
    from aiohttp.test_utils import TestClient, TestServer
    TO = aiohttp.ClientTimeout(total=6000)
    src = _T + '/p.rvt'; shutil.copy(ORIG, src); h0 = sha(src)
    md = tempfile.mkdtemp(dir=_T); models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
    async with TestClient(TestServer(server.make_app(models))) as c:
        await c.get('/api/m/m/saveinfo', timeout=TO)
        r = await c.post('/api/m/m/edit', json={'op': 'move', 'eid': EID, 'dx': 1.0, 'dy': 0.0, 'dz': 0.0}, timeout=TO); print('EDIT', r.status, (await r.text())[:160])
        r = await c.post('/api/m/m/save', json={}, timeout=TO); j = await r.json(); print('SAVE', r.status, str(j.get('code') or j.get('verify', {}).get('n_unexpected')), str(j.get('error'))[:300])
        if r.status == 200:
            assert sha(src) != h0 and sha(j['backup']) == h0, 'backup != original'
            if os.environ.get('T_KEEP'): shutil.copy(src, os.environ['T_KEEP'])
            print('ACCEPTED, backup==original'); return
    assert sha(src) == h0, 'original changed'
    print('probe done, original untouched')
if not os.path.exists(ORIG): print('skip'); sys.exit(0)
asyncio.run(run())
