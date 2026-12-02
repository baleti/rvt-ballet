"""c6x-rvtread 416: product HTTP edit + SAVE AS of 2025 Facades wall 802674 co-move (opt-in) via the savegate path; output kept at ~/c6x-pout/m295/p416.rvt for the Revit 2025 VM. Private copy, gate opened in a temp file only."""
import os, sys, asyncio, tempfile, json, shutil, hashlib, glob
_T = tempfile.mkdtemp(dir=os.environ.get('TMPDIR')); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
os.environ['RVTBALLET_SNAPSHOT_CACHE'] = '0'
json.dump({'rvt': {os.environ.get('PROBE_YEAR', '2025'): 'open'}}, open(_T + '/gate.json', 'w')); os.environ['SAVEGATE_GATE'] = _T + '/gate.json'
for p in (os.path.expanduser('~/rvt-research'), os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/src/savegate'), os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')): sys.path.insert(0, p)
_G = glob.glob(os.path.expanduser('~/rvt-research/corpus/' + os.environ.get('PROBE_REL', '2025/52_Snowdon_Towers_Sample_Facades.rvt') + '')); ORIG = _G[0] if _G else '/nonexistent'
EID = int(sys.argv[1]) if len(sys.argv) > 1 else 802674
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
        r = await c.post('/api/m/m/edit', json=json.loads(os.environ.get('PROBE_OP') or json.dumps({'op': 'move', 'eid': EID, 'dx': 1.0, 'dy': 0.0, 'dz': 0.0})), timeout=TO); print('EDIT', r.status, (await r.text())[:160])
        out = os.path.expanduser('~/c6x-pout/m295/' + os.environ.get('PROBE_OUT', 'p416.rvt')); r = await c.post('/api/m/m/saveas', json={'dest': out}, timeout=TO); print('SAVEAS', r.status, (await r.text())[:700].replace('\n', ' '), 'out_exists', os.path.exists(out))
    assert sha(src) == h0, 'original changed'
    print('probe done, original untouched')
if not os.path.exists(ORIG): print('skip'); sys.exit(0)
asyncio.run(run())
