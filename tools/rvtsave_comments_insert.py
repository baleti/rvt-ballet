"""COMMENTS-INSERT (item 124): in-place set_string Comments on an element that has NO Comments param yet (class has Comments elsewhere): must refuse cleanly (file untouched) or save exactly that element; RESTORE byte-identical. Derived from RESTORE-THEN-EDIT: save Mark on element A, RESTORE it, save Mark on a different element B: only B differs from the original, restore returns the original. Based on: IN-PLACE SAVE! of a Mark string edit on a PRIVATE copy of a real Autodesk .rvt (year gate opened in a temp file), then checks: status, backup == original, only the Mark changed (readback), RESTORE byte-identical. usage: rvtsave_inplace_mark.py SRC.rvt [KEEP.rvt]. Aggregate output only."""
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
    withc = {v['class'] for e, v in pr.items() if isinstance(v.get('params', {}).get('Comments'), str)}
    cands = [e for e, v in sorted(pr.items()) if e >= 1000 and v['class'] in withc and 'Comments' not in v.get('params', {})]
    res = {'cands': len(cands)}
    if not cands: print(res, 'NO_CANDIDATE'); return
    e = cands[0]; res['class'] = pr[e]['class']
    md = tempfile.mkdtemp(dir=_T); models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
    async with TestClient(TestServer(server.make_app(models))) as c:
        await c.get('/api/m/m/saveinfo')
        r = await c.post('/api/m/m/edit', json={'op': 'set_string', 'eid': e, 'param': 'Comments', 'value': 'ins124'}); res['edit'] = r.status; res['edit_msg'] = (await r.text())[:160]
        if r.status != 200: res['untouched'] = sha(src) == h0; print(res, 'REFUSED_OK' if res['untouched'] else 'CHECK'); return
        r = await c.post('/api/m/m/save', json={}, timeout=aiohttp.ClientTimeout(total=None)); j = await r.json(); res['save'] = r.status
        if r.status != 200: res['untouched'] = sha(src) == h0; res['err'] = str(j.get('error', ''))[:160]; print(res, 'REFUSED_OK' if res['untouched'] else 'CHECK'); return
        pr2 = save._read_params(open(src, 'rb').read()); res['only_target'] = [k for k in pr if pr[k] != pr2.get(k)] == [e]; res['value'] = pr2[e]['params'].get('Comments')
        if keep: shutil.copy(src, keep)
        r = await c.post('/api/m/m/restore', json={'n': 0, 'confirm': True}); res['restore'] = r.status; res['restore_identical'] = sha(src) == h0
    print(res, 'OK' if res['only_target'] and res['value'] == 'ins124' and res['restore_identical'] else 'CHECK')
asyncio.run(run(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None))
