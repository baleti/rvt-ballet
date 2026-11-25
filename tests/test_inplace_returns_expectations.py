"""c4x-rvtmatrix 261: the in-place SAVE! response must carry 'expectations' like SAVE AS (rvt_judge1 / rvt_expect_check replay them in the Revit VM).
Before the fix save_overwrite returned none and every in-place judge needed a second SAVE AS run (~18 min on a 28 MB file). Autodesk sample only, private copy.
Fails without the fix (KeyError/None), passes with it. Prints skipped when the sample is absent."""
import os, sys, asyncio, tempfile, shutil, json
S = os.path.expanduser(os.environ.get('EXP_SRC') or '~/rvt-research/corpus/2025/74_Construction-DefaultMetric.rte')
if not os.path.exists(S): print('skipped'); sys.exit(0)
_T = tempfile.mkdtemp(); os.environ.update(SAVEGATE_JOURNAL=_T + '/j', SAVEGATE_CACHE=_T + '/c', RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ALLOW_OVERWRITE='1', SAVEGATE_GATE=_T + '/gate.json', RVT_BALLET_CACHE=_T + '/bc', RVT_CORE_CACHE=_T + '/cc')
json.dump({'rvt': {str(y): 'open' for y in range(2015, 2030)}}, open(_T + '/gate.json', 'w'))
H = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, H)
for p in (os.path.expanduser('~/rvt-research'), os.path.expanduser('~/rvt-research/write-lab')): sys.path.insert(0, p)
from rvtballet import server
import rvt_params
g = lambda x: (x.get('params', x) if isinstance(x, dict) else {})
async def main():
    src = _T + '/copy' + os.path.splitext(S)[1]; shutil.copy(S, src)
    pr = rvt_params.params(src); eid = next(e for e, d in pr.items() if g(d).get('Comments') == '')
    from aiohttp.test_utils import TestClient, TestServer
    import aiohttp
    models = server.Models(); md = _T + '/m'; os.makedirs(md); models.m['m'] = {'dir': md, 'name': 'f', 'src': src}
    async with TestClient(TestServer(server.make_app(models)), timeout=aiohttp.ClientTimeout(total=None)) as c:
        r = await c.post('/api/m/m/edit', json={'op': 'set_string', 'eid': eid, 'param': 'Comments', 'value': 'expectations test'}); assert r.status == 200, await r.text()
        r = await c.post('/api/m/m/save', json={}); j = await r.json(); assert r.status == 200, j
        exp = j.get('expectations'); print('expectations', exp)
        assert exp and exp[0]['eid'] == eid, 'in-place SAVE! response carries no expectations: %r' % (exp,)
    print('OK in-place SAVE! returns expectations')
try: asyncio.run(main())
finally: shutil.rmtree(_T, ignore_errors=True)
