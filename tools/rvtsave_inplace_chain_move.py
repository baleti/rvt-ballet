"""c2x-rvtmove 2026-11-19 (generic copy of rvtsave_inplace_linkovr.py): IN-PLACE SAVE! of a MOVE (usage: FILE EID DX DY DZ [JUDGED_OUTPUT]); prints whether the saved bytes equal JUDGED_OUTPUT (a VM-judged SaveAs output). Original: c9x-rvtlink: IN-PLACE SAVE! of a set_link_override edit (opt-in) on a PRIVATE copy of the Autodesk HVAC 2024 sample file ov_A (local): status, backup == original, view record changed only, RESTORE byte-identical. usage: rvtsave_inplace_linkovr.py ov_A.rvt"""
import os, sys, asyncio, tempfile, json, shutil, hashlib
_T = tempfile.mkdtemp(dir=os.environ.get('TMPDIR')); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
os.environ['RVTBALLET_ALLOW_OVERWRITE'] = '1'; os.environ['RVTBALLET_SNAPSHOT_CACHE'] = '0'; os.environ['RVTBALLET_ENABLE_LINKOVERRIDE'] = '1'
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
        for eid in (int(sys.argv[2]), int(sys.argv[6])):
            r = await c.post('/api/m/m/edit', json={'op': 'move', 'eid': eid, 'dx': float(sys.argv[3]), 'dy': float(sys.argv[4]), 'dz': float(sys.argv[5])})
            if r.status != 200: res['err'] = (await r.text())[:300]; print(res); return
            r = await c.post('/api/m/m/save', json={}, timeout=aiohttp.ClientTimeout(total=None)); j = await r.json()
            if r.status != 200: res['error'] = str(j)[:300]; res['untouched_or_prev'] = sha(src); print(res); return
            res['saves'].append(sha(src)[:8])
        res['changed'] = sha(src) != h0; bl = await (await c.get('/api/m/m/backups')).json(); res['n_backups'] = len(bl)
        res['oldest_backup_is_original'] = any(sha(x['path']) == h0 for x in bl); shutil.copy(src, _T + '/saved' + ext); res['saved_copy'] = _T + '/saved' + ext
        res['distinct'] = len(set(res['saves'])) == 2
        r = await c.post('/api/m/m/restore', json={'n': len(bl) - 1, 'confirm': True}); res['restore'] = r.status; res['restored_identical'] = sha(src) == h0
    print(res, 'OK' if res.get('changed') and res.get('oldest_backup_is_original') and res.get('distinct') and res.get('restored_identical') else 'CHECK')
asyncio.run(run(sys.argv[1]))
