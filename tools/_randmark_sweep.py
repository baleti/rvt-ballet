"""c2x-rvtsave 116: N random elements x random Mark length/charset, each its own in-place SAVE! on a fresh private copy; only the target changes, restore identical.
usage: _randmark_sweep.py SAMPLE.rvt N [SEED]"""
import os, sys, asyncio, tempfile, json, shutil, hashlib, random
_T = tempfile.mkdtemp(); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
os.environ['RVTBALLET_ALLOW_OVERWRITE'] = '1'; os.environ['RVTBALLET_SNAPSHOT_CACHE'] = '0'; os.environ['RVT_CORE_NOCACHE'] = '1'
json.dump({'rvt': {'2024': 'open', '2025': 'open', '2026': 'open'}}, open(_T + '/gate.json', 'w')); os.environ['SAVEGATE_GATE'] = _T + '/gate.json'
sys.path[:0] = [os.path.expanduser('~/src/savegate'), os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')]
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
async def run(orig, n, seed):
    from rvtballet import save, server
    from aiohttp.test_utils import TestClient, TestServer
    rnd = random.Random(seed); allp = save._read_params(open(orig, 'rb').read())
    cand = [(k, v['params']['Mark']) for k, v in sorted(allp.items()) if k >= 1000 and isinstance(v.get('params', {}).get('Mark'), str)]
    bad = 0; alpha = ['abcXYZ019', 'café über', '漢字', ' pad ', 'a<b&"c\'']
    src = _T + '/p.rvt'; shutil.copy(orig, src); h0 = sha(src); md = tempfile.mkdtemp(dir=_T); models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
    async with TestClient(TestServer(server.make_app(models)), timeout=__import__('aiohttp').ClientTimeout(total=None)) as c:
        await c.get('/api/m/m/saveinfo')
        for i in range(n):
            eid, _ = rnd.choice(cand); cur = save._read_params(open(src, 'rb').read())[eid]['params']['Mark']
            val = ''.join(rnd.choice(rnd.choice(alpha)) for _ in range(rnd.choice([1, 2, 7, 31, 127, 128, 129, 300, 1000]))) 
            before = save._read_params(open(src, 'rb').read())
            r = await c.post('/api/m/m/edit', json={'op': 'set_string', 'eid': eid, 'param': 'Mark', 'value': val, 'match': cur}); e1 = r.status
            if e1 != 200: print(i, eid, len(val), 'edit refused', e1, flush=True); continue
            r = await c.post('/api/m/m/save', json={}); ok = r.status == 200
            after = save._read_params(open(src, 'rb').read()); only = [k for k in before if before[k] != after.get(k)] == [eid] and after[eid]['params']['Mark'] == val
            if not (ok and only): bad += 1
            print(i, eid, len(val), 'save', r.status, 'only_target', only, 'rss_mb', int([l for l in open('/proc/self/status') if l.startswith('VmRSS')][0].split()[1]) // 1024, flush=True)
        if os.environ.get('KEEP'): shutil.copy(src, os.environ['KEEP']); print('kept', os.environ['KEEP'], flush=True)
        rr = await c.post('/api/m/m/restore', json={'n': n - 1, 'confirm': True}); print('restore oldest', rr.status, 'identical', sha(src) == h0, 'BAD', bad, flush=True)
asyncio.run(run(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else 1)); sys.exit(0)
