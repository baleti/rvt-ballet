"""c2x-rvtquery 2026-12-03: read-only scan: try set_text on each given TextNote id in ONE edit session on a private copy, NEVER save. Prints accepted/refused with the reason per id (refusal of formatted/multi-run notes must show up). usage: FILE ID[,ID...]; SCAN_OP='{"op":"set_string","param":"Mark","value":"Q"}' scans another op (added for the group-guard audit, item 100)"""
import os, sys, asyncio, tempfile, json, shutil
_T = tempfile.mkdtemp(dir=os.environ.get('TMPDIR')); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
os.environ['RVTBALLET_SNAPSHOT_CACHE'] = '0'; os.environ['RVTBALLET_ENABLE_TEXTCONTENT'] = '1'
sys.path[:0] = [os.path.expanduser('~/src/savegate'), os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')]
async def run(orig, ids):
    from rvtballet import server
    from aiohttp.test_utils import TestClient, TestServer
    src = _T + '/p.rvt'; shutil.copy(orig, src); md = tempfile.mkdtemp(dir=_T); models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
    async with TestClient(TestServer(server.make_app(models))) as c:
        await c.get('/api/m/m/saveinfo')
        for i in ids:
            r = await c.post('/api/m/m/edit', json=dict(json.loads(os.environ.get('SCAN_OP', '{"op": "set_text", "value": "Scan text"}')), eid=i))
            print(i, 'ACCEPTED' if r.status == 200 else 'REFUSED', '' if r.status == 200 else (await r.text())[:160], flush=True)
    shutil.rmtree(_T, ignore_errors=True)
asyncio.run(run(sys.argv[1], [int(x) for x in sys.argv[2].split(',')]))
