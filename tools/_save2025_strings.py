"""c2x-rvtsave 114: in-place SAVE! string-edit variants on a private copy of a sample; keeps each output + expectation json and writes a rvt_judge1 batch TSV.
usage: _save2025_strings.py YEAR SAMPLE.rvt OUTDIR   (env KEEP_ONLY ignored)"""
import os, sys, asyncio, tempfile, json, shutil, hashlib
_T = tempfile.mkdtemp(); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
os.environ['RVTBALLET_ALLOW_OVERWRITE'] = '1'; os.environ['RVTBALLET_SNAPSHOT_CACHE'] = '0'; os.environ['RVT_CORE_NOCACHE'] = '1'
json.dump({'rvt': {'2024': 'open', '2025': 'open', '2026': 'open'}}, open(_T + '/gate.json', 'w')); os.environ['SAVEGATE_GATE'] = _T + '/gate.json'
sys.path[:0] = [os.path.expanduser('~/src/savegate'), os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')]
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
async def run(y, orig, out):
    from rvtballet import save, server
    from aiohttp.test_utils import TestClient, TestServer
    os.makedirs(out, exist_ok=True); allp = save._read_params(open(orig, 'rb').read())
    em = next((k, v['params']['Mark']) for k, v in sorted(allp.items()) if k >= 1000 and isinstance(v.get('params', {}).get('Mark'), str))
    ec = next(((k, v['params']['Comments']) for k, v in sorted(allp.items()) if k >= 1000 and k != em[0] and isinstance(v.get('params', {}).get('Comments'), str) and v['params']['Comments']), None) or next((k, v['params']['Comments']) for k, v in sorted(allp.items()) if k >= 1000 and k != em[0] and isinstance(v.get('params', {}).get('Comments'), str))
    V = [('c1', ec, 'Comments', 'Q'), ('c255', ec, 'Comments', 'x' * 255), ('ccjk', ec, 'Comments', '漢字テスト'), ('cempty', ec, 'Comments', ''), ('msp', em, 'Mark', '  sp ace  ')]
    _only = os.environ.get('VARIANTS'); V = [v for v in V if not _only or v[0] in _only.split(',')]
    rows = []
    for name, (eid, old), p, val in V:
        src = _T + '/%s.rvt' % name; shutil.copy(orig, src); h0 = sha(src); md = tempfile.mkdtemp(dir=_T); models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
        async with TestClient(TestServer(server.make_app(models)), timeout=__import__('aiohttp').ClientTimeout(total=None)) as c:
            await c.get('/api/m/m/saveinfo')
            r = await c.post('/api/m/m/edit', json={'op': 'set_string', 'eid': eid, 'param': p, 'value': val, 'match': old}); e1 = r.status
            r = await c.post('/api/m/m/save', json={}); j = await r.json(); ok = r.status == 200
            after = save._read_params(open(src, 'rb').read()); only = [k for k in allp if allp[k] != after.get(k)] == [eid] and after[eid]['params'][p] == val
            if ok and only:
                shutil.copy(src, '%s/%s.rvt' % (out, name)); json.dump([{'kind': 'param', 'eid': eid, 'name': p, 'type': 'String', 'value': val}], open('%s/exp_%s.json' % (out, name), 'w'))
                rows.append('\t'.join([str(y), orig, '%s/%s.rvt' % (out, name), '%s/exp_%s.json' % (out, name), str(eid), 'c2x114_%s_%s' % (y, name)]))
            rr = await c.post('/api/m/m/restore', json={'n': 0, 'confirm': True}) if ok else None
            print(name, 'edit', e1, 'save', r.status, 'only_target', only, 'restore_identical', sha(src) == h0, flush=True)
    open(out + '/cases.tsv', 'w').write('\n'.join(rows) + '\n')
asyncio.run(run(int(sys.argv[1]), sys.argv[2], sys.argv[3])); sys.exit(0)
