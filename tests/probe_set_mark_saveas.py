"""c6x-rvtmatrix: SAVE AS of set_string Mark on duct 1365188 (Autodesk 2024 HVAC, private copy; gate opened in a temp file only). Output kept at ~/c6x-rm/hvacYY_mark.rvt next to the source copy hvac%s_' % YEAR[2:] + 'src.rvt for a Revit VM open (audit on)."""
import os, sys
import asyncio, tempfile, json, shutil, hashlib, glob
YEAR = os.environ.get('YEAR', '2024')
_T = tempfile.mkdtemp(dir=os.environ.get('TMPDIR')); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
os.environ['RVTBALLET_SNAPSHOT_CACHE'] = '0'
json.dump({'rvt': {YEAR: 'open'}}, open(_T + '/gate.json', 'w')); os.environ['SAVEGATE_GATE'] = _T + '/gate.json'
for p in (os.path.expanduser('~/rvt-research'), os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/src/savegate'), os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')): sys.path.insert(0, p)
_G = glob.glob(os.path.expanduser('~/rvt-research/corpus/%s/*HVAC*.rvt' % YEAR)); ORIG = _G[0] if _G else '/nonexistent'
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
        r = await c.post('/api/m/m/edit', json={'op': 'set_string', 'eid': EID, 'param': 'Mark', 'value': 'RVTM24'}, timeout=TO); print('EDIT', r.status, (await r.text())[:160])
        out = os.path.expanduser('~/c6x-rm/hvac%s_' % YEAR[2:] + 'mark.rvt'); shutil.copy(ORIG, os.path.expanduser('~/c6x-rm/hvac%s_' % YEAR[2:] + 'src.rvt')); r = await c.post('/api/m/m/saveas', json={'dest': out}, timeout=TO); print('SAVEAS', r.status, (await r.text())[:700].replace('\n', ' '), 'out_exists', os.path.exists(out))
    assert sha(src) == h0, 'original changed'
    print('probe done, original untouched')
if not os.path.exists(ORIG): print('skip'); sys.exit(0)
asyncio.run(run())
