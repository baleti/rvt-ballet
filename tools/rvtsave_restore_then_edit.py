"""RESTORE-THEN-EDIT: save Mark on element A, RESTORE it, save Mark on a different element B: only B differs from the original, restore returns the original. Based on: IN-PLACE SAVE! of a Mark string edit on a PRIVATE copy of a real Autodesk .rvt (year gate opened in a temp file), then checks: status, backup == original, only the Mark changed (readback), RESTORE byte-identical. usage: rvtsave_inplace_mark.py SRC.rvt [KEEP.rvt]. Aggregate output only."""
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
    A, B = c0[0], c0[-1]; res = {}
    md = tempfile.mkdtemp(dir=_T); models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
    async with TestClient(TestServer(server.make_app(models))) as c:
        await c.get('/api/m/m/saveinfo')
        for tag, (e, old), val in (('A', A, 'RSA'), ('B', B, 'RSB')):
            r = await c.post('/api/m/m/edit', json={'op': 'set_string', 'eid': e, 'param': 'Mark', 'value': val, 'match': old}); res[tag + '_edit'] = r.status
            r = await c.post('/api/m/m/save', json={}, timeout=aiohttp.ClientTimeout(total=None)); j = await r.json(); res[tag + '_save'] = r.status
            if r.status != 200: res['err'] = str(j.get('error', ''))[:200]; print(res, 'CHECK'); return
            pr2 = save._read_params(open(src, 'rb').read()); res[tag + '_only_target'] = [k for k in pr if pr[k] != pr2.get(k)] == [e]
            if tag == 'A':
                r = await c.post('/api/m/m/restore', json={'n': 0, 'confirm': True}); res['restore1'] = r.status; res['restore1_identical'] = sha(src) == h0
            else:
                if keep: shutil.copy(src, keep)
        r = await c.post('/api/m/m/restore', json={'n': 0, 'confirm': True}); res['restore2'] = r.status
        bl = await (await c.get('/api/m/m/backups')).json(); res['backups'] = len(bl)
        res['final_identical'] = sha(src) == h0
    print(res, 'OK' if res.get('A_only_target') and res.get('B_only_target') and res.get('restore1_identical') and res['final_identical'] else 'CHECK')
asyncio.run(run(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None))
