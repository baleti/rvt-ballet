"""c1x-rvtsave 257: set_string Comments value containing NUL through the server edit API + in-place SAVE!: refused at edit or save with the source byte-identical,
or saved with the value read back exactly. Skips when the seed is absent."""
import asyncio, hashlib, json, os, shutil, sys, tempfile
S = os.path.expanduser("~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte")
if not os.path.exists(S): print("skipped"); sys.exit(0)
_T = tempfile.mkdtemp()
os.environ.update(SAVEGATE_JOURNAL=_T + '/j', SAVEGATE_CACHE=_T + '/c', RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ALLOW_OVERWRITE='1', RVTBALLET_SNAPSHOT_CACHE='0', RVTPLAT_MEM_GB='3', RVT_CORE_NOCACHE='1')
json.dump({'rvt': {'2024': 'open'}}, open(_T + '/gate.json', 'w')); os.environ['SAVEGATE_GATE'] = _T + '/gate.json'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
async def run():
    from rvtballet import server
    from aiohttp.test_utils import TestClient, TestServer
    src = _T + '/p.rte'; shutil.copy(S, src); h0 = sha(src); md = _T + '/m'; os.makedirs(md)
    models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
    async with TestClient(TestServer(server.make_app(models))) as c:
        await c.get('/api/m/m/saveinfo')
        e = await c.post('/api/m/m/edit', json={'op': 'set_string', 'eid': 24, 'param': 'Comments', 'value': 'a\x00b', 'match': ''})
        et = (await e.text())[:200]; print('edit', e.status, et)
        if e.status != 200: assert sha(src) == h0; print('refused at edit, untouched'); return
        r = await c.post('/api/m/m/save', json={}); rt = (await r.text())[:200]; print('save', r.status, rt)
        if r.status != 200: assert sha(src) == h0, 'save refused but source changed'; print('refused at save, untouched'); return
        print('saved; value readback not checkable here, treat as FAIL until VM-judged'); sys.exit(4)
asyncio.run(run())
