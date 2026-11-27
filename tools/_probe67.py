"""Probe: set_string Mark/Comments on elements of different kinds (low ids, types); report edit status + reason. Aggregate output."""
import os, sys, asyncio, tempfile, json, shutil, collections
_T = tempfile.mkdtemp(); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; os.environ['RVTBALLET_SNAPSHOT_CACHE'] = '0'
json.dump({'rvt': {'2024': 'open'}}, open(_T + '/gate.json', 'w')); os.environ['SAVEGATE_GATE'] = _T + '/gate.json'
sys.path[:0] = [os.path.expanduser('~/src/savegate'), os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')]
SRC = os.path.expanduser('~/rvt-research/corpus/2024/42_Snowdon_Towers_Sample_HVAC.rvt')
async def run():
    from rvtballet import save, server
    from aiohttp.test_utils import TestClient, TestServer
    src = _T + '/p.rvt'; shutil.copy(SRC, src)
    pr = save._read_params(open(src, 'rb').read())
    with_mark = sorted(e for e, v in pr.items() if 'Mark' in v.get('params', {}))
    low = [e for e in with_mark if pr[e]['class']=='MaterialElem'][:2]; typ = [e for e in with_mark if pr[e]['class']=='RvtLinkInstance'][:2]
    print('keys sample', list(next(iter(pr.values())).keys()), 'with_mark', len(with_mark), 'low', low, 'typ', typ)
    md = tempfile.mkdtemp(dir=_T); models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
    out = collections.Counter()
    async with TestClient(TestServer(server.make_app(models))) as c:
        await c.get('/api/m/m/saveinfo')
        for e in low + typ:
            for p in ('Mark', 'Comments'):
                v = pr[e]['params'].get(p)
                r = await c.post('/api/m/m/edit', json={'op': 'set_string', 'eid': e, 'param': p, 'value': 'PROBE67', 'match': v if isinstance(v, str) else ''})
                t = (await r.text())[:160]; print(e, p, r.status, t)
asyncio.run(run())
