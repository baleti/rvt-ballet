"""c2x-rvtquery 2026-12-03: IN-PLACE SAVE! of a set_text edit (TextNote content, opt-in) on a PRIVATE copy of an Autodesk sample. usage: FILE EID TEXT [EID TEXT ...]. Prints status, changed, original == oldest backup, restore byte-identical; saved copy kept for the Revit VM judge. Adapted from rvtsave_inplace_chain_move.py."""
import os, sys, asyncio, tempfile, json, shutil, hashlib
_T = tempfile.mkdtemp(dir=os.environ.get('TMPDIR')); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
os.environ['RVTBALLET_ALLOW_OVERWRITE'] = '1'; os.environ['RVTBALLET_SNAPSHOT_CACHE'] = '0'; os.environ['RVTBALLET_ENABLE_LINKOVERRIDE'] = '1'; os.environ['RVTBALLET_ENABLE_TEXTCONTENT'] = '1'
json.dump({'rvt': {'2024': 'open', '2025': 'open', '2026': 'open'}}, open(_T + '/gate.json', 'w')); os.environ['SAVEGATE_GATE'] = _T + '/gate.json'
sys.path[:0] = [os.path.expanduser('~/src/savegate'), os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')]
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
async def run(orig):
    from rvtballet import server
    from aiohttp.test_utils import TestClient, TestServer
    import aiohttp
    ext = os.path.splitext(orig)[1]; src = _T + '/p' + ext; shutil.copy(orig, src); h0 = sha(src); res = {}
    md = tempfile.mkdtemp(dir=_T); models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
    async with TestClient(TestServer(server.make_app(models))) as c:
        await c.get('/api/m/m/saveinfo')
        res['saves'] = []
        if os.environ.get('SETTEXT_MOVE'):      # item 86: also MOVE the first note (dx,dy,dz in feet) in the same save
            dx, dy, dz = [float(x) for x in os.environ['SETTEXT_MOVE'].split(',')]
            r = await c.post('/api/m/m/edit', json={'op': 'move', 'eid': int(sys.argv[2]), 'dx': dx, 'dy': dy, 'dz': dz})
            if r.status != 200: res['err'] = (await r.text())[:300]; print(res); return
        for k in range(2, len(sys.argv) - 1, 2):      # FILE EID TEXT [EID TEXT ...]: several set_text ops in ONE save (c2x-rvtquery item 85)
            r = await c.post('/api/m/m/edit', json={'op': 'set_text', 'eid': int(sys.argv[k]), 'value': sys.argv[k + 1]})
            if r.status != 200: res['err'] = (await r.text())[:300]; print(res); return
        r = await c.post('/api/m/m/save', json={}, timeout=aiohttp.ClientTimeout(total=None)); j = await r.json()
        if r.status != 200: res['error'] = str(j)[:300]; res['untouched_or_prev'] = sha(src) == h0; print(res); return
        res['saves'].append(sha(src)[:8])
        res['changed'] = sha(src) != h0; bl = await (await c.get('/api/m/m/backups')).json(); res['n_backups'] = len(bl)
        res['oldest_backup_is_original'] = any(sha(x['path']) == h0 for x in bl); shutil.copy(src, _T + '/saved' + ext); res['saved_copy'] = _T + '/saved' + ext
        res['distinct'] = len(res['saves']) == 1
        r = await c.post('/api/m/m/restore', json={'n': len(bl) - 1, 'confirm': True}); res['restore'] = r.status; res['restored_identical'] = sha(src) == h0
    print(res, 'OK' if res.get('changed') and res.get('oldest_backup_is_original') and res.get('distinct') and res.get('restored_identical') else 'CHECK')
asyncio.run(run(sys.argv[1]))
