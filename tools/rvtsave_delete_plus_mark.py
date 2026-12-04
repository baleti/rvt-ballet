"""MIXED-BATCH (item 162): ONE in-place save = delete of a FamilyInstance (DEL_EID env, default 1394232) + Mark set on the first Mark element; checks only those two changes, RESTORE identical. Derived from RESTORE-THEN-EDIT: save Mark on element A, RESTORE it, save Mark on a different element B: only B differs from the original, restore returns the original. Based on: IN-PLACE SAVE! of a Mark string edit on a PRIVATE copy of a real Autodesk .rvt (year gate opened in a temp file), then checks: status, backup == original, only the Mark changed (readback), RESTORE byte-identical. usage: rvtsave_inplace_mark.py SRC.rvt [KEEP.rvt]. Aggregate output only."""
import os, sys, asyncio, tempfile, json, shutil, hashlib, re
_T = tempfile.mkdtemp(dir=os.environ.get('TMPDIR')); import atexit; atexit.register(shutil.rmtree, _T, True)
os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
os.environ['RVTBALLET_ALLOW_OVERWRITE'] = '1'; os.environ['RVTBALLET_ENABLE_DELETE'] = '1'; os.environ['RVTBALLET_SNAPSHOT_CACHE'] = '0'
json.dump({'rvt': {'2024': 'open', '2026': 'open'}}, open(_T + '/gate.json', 'w')); os.environ['SAVEGATE_GATE'] = _T + '/gate.json'
sys.path[:0] = [os.path.expanduser('~/src/savegate'), os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')]
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
async def run(orig, keep):
    from rvtballet import save, server
    from aiohttp.test_utils import TestClient, TestServer
    import aiohttp
    src = _T + '/p.rvt'; shutil.copy(orig, src); h0 = sha(src)
    from savegate import rvt_elements as R
    d0 = R.elements(open(src, 'rb').read()); n0 = len(d0)
    pr = save._read_params(open(src, 'rb').read())
    c0 = [(e, v['params']['Mark']) for e, v in sorted(pr.items()) if e >= 1000 and isinstance(v.get('params', {}).get('Mark'), str)]
    de = int(os.environ.get('DEL_EID', '1394232')); A = c0[0]; res = {'del': de, 'mark_eid': A[0], 'n0': n0}; T = aiohttp.ClientTimeout(total=None)
    md = tempfile.mkdtemp(dir=_T); models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
    async with TestClient(TestServer(server.make_app(models))) as c:
        await c.get('/api/m/m/saveinfo', timeout=T)
        cands = [de] + [e for e, v in sorted(d0.items()) if e > 1000 and v.startswith('FamilyInstance|') and e != de][:int(os.environ.get('DEL_SWEEP', '0'))]
        tried = []
        for de in cands:      # refused edits stage nothing, so walk the list until one delete is accepted (DEL_SWEEP=N more candidates)
            r = await c.post('/api/m/m/edit', json={'op': 'delete', 'eid': de}, timeout=T); res['del_edit'] = r.status; tried.append((de, r.status))
            if r.status == 200: break
            res['msg'] = (await r.text())[:160]
        res['del'] = de; res['tried'] = len(tried)
        if r.status != 200: res['untouched'] = sha(src) == h0; print(res, 'REFUSED'); return
        r = await c.post('/api/m/m/edit', json={'op': 'set_string', 'eid': A[0], 'param': 'Mark', 'value': 'MX162', 'match': A[1]}, timeout=T); res['mark_edit'] = r.status
        r = await c.post('/api/m/m/save', json={}, timeout=T); j = await r.json(); res['save'] = r.status
        if r.status != 200: res['err'] = str(j.get('error', ''))[:200]; res['untouched'] = sha(src) == h0; print(res, 'REFUSED_SAVE'); return
        d1 = R.elements(open(src, 'rb').read()); res['n1'] = len(d1); res['deleted_gone'] = de not in d1
        pr2 = save._read_params(open(src, 'rb').read()); ch = sorted(k for k in pr if pr[k] != pr2.get(k)); res['changed'] = ch; res['mark_ok'] = pr2.get(A[0], {}).get('params', {}).get('Mark') == 'MX162'
        if keep: shutil.copy(src, keep)
        r = await c.post('/api/m/m/restore', json={'n': 0, 'confirm': True}); res['restore'] = r.status; res['restore_identical'] = sha(src) == h0
    ok = res['deleted_gone'] and res['mark_ok'] and res['restore_identical'] and res['n1'] == n0 - 1 and set(ch) <= {de, A[0]}
    print(res, 'OK' if ok else 'CHECK')
asyncio.run(run(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None))
