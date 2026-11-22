"""SAVE AS of a Mark edit on a PRIVATE copy: source must stay byte-identical, dest must differ only in the target element. Args: src.rvt dest.rvt"""
import os, sys, asyncio, tempfile, json, shutil, hashlib
_T = tempfile.mkdtemp(dir=os.environ.get('TMPDIR')); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; os.environ['RVTBALLET_SNAPSHOT_CACHE'] = '0'
json.dump({'rvt': {'2024': 'open', '2025': 'open', '2026': 'open'}}, open(_T + '/gate.json', 'w')); os.environ['SAVEGATE_GATE'] = _T + '/gate.json'
sys.path[:0] = [os.path.expanduser('~/src/savegate'), os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')]
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
async def run(orig, dest):
    from rvtballet import save, server
    from aiohttp.test_utils import TestClient, TestServer
    import aiohttp
    src = _T + '/p.rvt'; shutil.copy(orig, src); h0 = sha(src)
    pr = save._read_params(open(src, 'rb').read())
    c0 = [(e, v['params']['Mark']) for e, v in sorted(pr.items()) if e >= 1000 and isinstance(v.get('params', {}).get('Mark'), str)]
    if not c0: print('NO_CANDIDATE'); return
    e, old = c0[0]; md = tempfile.mkdtemp(dir=_T); models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
    async with TestClient(TestServer(server.make_app(models))) as c:
        await c.get('/api/m/m/saveinfo')
        r = await c.post('/api/m/m/edit', json={'op': 'set_string', 'eid': e, 'param': 'Mark', 'value': 'saveasM1', 'match': old}); print({'edit': r.status}, flush=True)
        r = await c.post('/api/m/m/saveas', json={'dest': dest}, timeout=aiohttp.ClientTimeout(total=None)); print({'saveas': r.status, 'body': (await r.text())[:150]}, flush=True)
    ok = os.path.exists(dest)
    out = {'source_unchanged': sha(src) == h0, 'dest_exists': ok}
    if ok:
        after = save._read_params(open(dest, 'rb').read())
        out['only_target'] = [k for k in pr if pr[k] != after.get(k)] == [e] and after[e]['params']['Mark'] == 'saveasM1'
    print(out, 'done', flush=True); sys.exit(0)
asyncio.run(run(sys.argv[1], sys.argv[2]))
