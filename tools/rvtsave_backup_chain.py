"""BACKUP-CHAIN (item 145): Mark save A, Mark save B (no restore between), RESTORE newest backup must give the post-A bytes, RESTORE oldest backup must give the original bytes. Derived from RESTORE-THEN-EDIT: save Mark on element A, RESTORE it, save Mark on a different element B: only B differs from the original, restore returns the original. Based on: IN-PLACE SAVE! of a Mark string edit on a PRIVATE copy of a real Autodesk .rvt (year gate opened in a temp file), then checks: status, backup == original, only the Mark changed (readback), RESTORE byte-identical. usage: rvtsave_inplace_mark.py SRC.rvt [KEEP.rvt]. Aggregate output only."""
import os, sys, asyncio, tempfile, json, shutil, hashlib, re
_T = tempfile.mkdtemp(dir=os.environ.get('TMPDIR')); import atexit; atexit.register(shutil.rmtree, _T, True)
os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
os.environ['RVTBALLET_ALLOW_OVERWRITE'] = '1'; os.environ['RVTBALLET_SNAPSHOT_CACHE'] = '0'
json.dump({'rvt': {'2024': 'open', '2026': 'open'}}, open(_T + '/gate.json', 'w')); os.environ['SAVEGATE_GATE'] = _T + '/gate.json'
sys.path[:0] = [os.path.expanduser('~/src/savegate'), os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')]
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
async def run(orig, keep):
    from rvtballet import save, server
    from aiohttp.test_utils import TestClient, TestServer
    import aiohttp
    src = _T + '/p.rvt'; shutil.copy(orig, src); h0 = sha(src)
    pr = save._read_params(open(src, 'rb').read())
    c0 = [(e, v['params']['Mark']) for e, v in sorted(pr.items()) if e >= 1000 and isinstance(v.get('params', {}).get('Mark'), str)]
    A, B = c0[0], c0[-1]; res = {}; hs = {}
    md = tempfile.mkdtemp(dir=_T); models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
    async with TestClient(TestServer(server.make_app(models))) as c:
        await c.get('/api/m/m/saveinfo')
        for tag, (e, old), val in (('A', A, 'CHA'), ('B', B, 'CHB')):
            r = await c.post('/api/m/m/edit', json={'op': 'set_string', 'eid': e, 'param': 'Mark', 'value': val, 'match': old}); res[tag + '_edit'] = r.status
            r = await c.post('/api/m/m/save', json={}, timeout=aiohttp.ClientTimeout(total=None)); res[tag + '_save'] = r.status
            if r.status != 200: print(res, 'CHECK'); return
            hs[tag] = sha(src)
        bl = await (await c.get('/api/m/m/backups')).json(); res['backups'] = len(bl); res['bk_sha_match_A'] = sha(bl[0]['path']) == hs['A']; res['bk_sha_oldest_orig'] = sha(bl[-1]['path']) == h0
        r = await c.post('/api/m/m/restore', json={'n': 0, 'confirm': True}); res['restore_newest'] = r.status; res['is_A'] = sha(src) == hs['A']
        bl = await (await c.get('/api/m/m/backups')).json()
        oldest = len(bl) - 1; r = await c.post('/api/m/m/restore', json={'n': oldest, 'confirm': True}); res['restore_oldest'] = r.status; res['is_orig'] = sha(src) == h0
    ok = res.get('bk_sha_match_A') and res.get('bk_sha_oldest_orig') and res.get('is_A') and res.get('is_orig')
    print(res, 'OK' if ok else 'CHECK')
asyncio.run(run(sys.argv[1], None))
