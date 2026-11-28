"""usage: EDITS=JSON rvtsave_inplace_multi.py SOURCE KEEP_OUTPUT. c3x-opusjudge: product IN-PLACE SAVE! (server API, real savegate, backup, restore) of a LIST of string edits, optionally as a chain of saves.
EDITS env = JSON list of saves, each a list of {eid|pick, param, value}; pick: 'first', 'second', 'last' (by id among elements with a string param), 'all66' (every candidate).
Prints per save: status, only the targeted (eid, param) changed, then restores and checks the original is byte-identical. Keeps the final file."""
import os, sys, asyncio, tempfile, json, shutil, hashlib
_T = tempfile.mkdtemp(dir=os.environ.get('TMPDIR')); import atexit; atexit.register(shutil.rmtree, _T, True)
os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
os.environ['RVTBALLET_ALLOW_OVERWRITE'] = '1'; os.environ['RVTBALLET_SNAPSHOT_CACHE'] = '0'
json.dump({'rvt': {'2024': 'open', '2025': 'open', '2026': 'open'}}, open(_T + '/gate.json', 'w')); os.environ['SAVEGATE_GATE'] = _T + '/gate.json'
sys.path[:0] = [os.path.expanduser('~/src/savegate'), os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')]
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
async def run(orig, keep):
    from rvtballet import save, server
    from aiohttp.test_utils import TestClient, TestServer
    import aiohttp
    src = _T + '/p.rvt'; shutil.copy(orig, src); h0 = sha(src)
    pr0 = save._read_params(open(src, 'rb').read())
    def cands(p): return [e for e, v in sorted(pr0.items()) if e >= 1000 and isinstance(v.get('params', {}).get(p), str)]
    saves = json.loads(os.environ['EDITS']); final = {}; out = []; types = {}
    md = tempfile.mkdtemp(dir=_T); models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
    async with TestClient(TestServer(server.make_app(models))) as c:
        await c.get('/api/m/m/saveinfo')
        for sv in saves:
            pr = save._read_params(open(src, 'rb').read()); want = {}
            for ed in sv:
                if 'op' in ed:  # generic op (e.g. set_num): posted as given; expectation type from 'type' (default Double)
                    r = await c.post('/api/m/m/edit', json={k: v for k, v in ed.items() if k != 'type'})
                    if r.status != 200: print('EDIT', ed.get('eid'), r.status, (await r.text())[:200], 'untouched' if sha(src) == h0 else 'CHANGED'); return
                    want[(ed['eid'], ed['param'])] = ed['value']; types[(ed['eid'], ed['param'])] = ed.get('type', 'Double'); continue
                cs = cands(ed['param']); ids = cs if ed.get('pick') == 'all66' else [ed['eid']] if 'eid' in ed else [{'first': cs[0], 'second': cs[1], 'last': cs[-1]}[ed['pick']]]
                for e in ids:
                    r = await c.post('/api/m/m/edit', json={'op': 'set_string', 'eid': e, 'param': ed['param'], 'value': ed['value'], 'match': pr[e]['params'][ed['param']]})
                    if r.status != 200: print('EDIT', e, r.status, (await r.text())[:200]); return
                    want[(e, ed['param'])] = ed['value']
            r = await c.post('/api/m/m/save', json={}, timeout=aiohttp.ClientTimeout(total=None)); j = await r.json()
            if r.status != 200: print('SAVE', r.status, str(j)[:300], 'untouched' if sha(src) == h0 else 'CHANGED'); return
            pr2 = save._read_params(open(src, 'rb').read())
            diff = {(e, p) for e in pr for p in set(pr[e].get('params', {})) | set(pr2.get(e, {}).get('params', {})) if pr[e].get('params', {}).get(p) != pr2.get(e, {}).get('params', {}).get(p)}
            eq = lambda a, b: abs(a - b) <= 1e-9 * max(1, abs(b)) if isinstance(a, float) and isinstance(b, (int, float)) else a == b
            ok = diff == {k for k, v in want.items() if not eq(pr[k[0]]['params'][k[1]], v)} and all(eq(pr2[e]['params'][p], v) for (e, p), v in want.items())
            final.update(want); out.append({'save': 200, 'edits': len(want), 'only_targets': ok})
        if keep: shutil.copy(src, keep)
        bl = await (await c.get('/api/m/m/backups')).json()
        r = await c.post('/api/m/m/restore', json={'n': len(bl) - 1, 'confirm': True}); restored = sha(src) == h0
    json.dump([{'kind': 'param', 'eid': e, 'name': p, 'type': types.get((e, p), 'String'), 'value': v} for (e, p), v in sorted(final.items())], open(keep + '.exp.json', 'w'), ensure_ascii=False)
    print(out, 'backups', len(bl), 'restore_oldest_identical', restored, 'OK' if all(o['only_targets'] for o in out) and restored else 'CHECK')
if os.path.exists(sys.argv[2]) or os.path.realpath(sys.argv[2]) == os.path.realpath(sys.argv[1]): sys.exit('refused: KEEP_OUTPUT exists or equals SOURCE')
asyncio.run(run(sys.argv[1], sys.argv[2]))
