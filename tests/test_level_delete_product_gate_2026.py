"""Product path (viewer edit + SAVE AS through savegate) of a level delete with Revit's cascade (RVTBALLET_DELETE_LEVEL_CASCADE=1) on the
Autodesk Construction 2026 template, level 5877. Before (c2x-opusmoves 2026-11-27) the gate refused it: the survivors rewritten by the twin
rules (section ExtentElems 2309/2346/2358 rule A, SketchPlane 11873 rule C) were not declared ('changed el:11873', header_list, record_identity).
Now they are declared modified and the save passes with 0 unexpected; the original stays byte-identical. Skipped when the sample is absent."""
import os, sys, glob, asyncio, tempfile, json, shutil, hashlib, pytest
B = glob.glob(os.path.expanduser('~/rvt-research/corpus/2026/*Construction-DefaultMetric.rte'))
pytestmark = pytest.mark.skipif(not B, reason='Autodesk 2026 Construction template not present')

def test_level_delete_product_gate(monkeypatch):
    T = tempfile.mkdtemp()
    json.dump({'rvt': {'2026': 'open'}}, open(T + '/gate.json', 'w'))
    for k, v in (('SAVEGATE_JOURNAL', T + '/j'), ('SAVEGATE_CACHE', T + '/c'), ('SAVEGATE_GATE', T + '/gate.json'), ('RVTBALLET_EDIT_BACKEND', 'rvtedit'),
                 ('RVTBALLET_SNAPSHOT_CACHE', '0'), ('RVTBALLET_DELETE_LEVEL_CASCADE', '1'), ('RVTBALLET_ENABLE_DELETE', '1'), ('RVTBALLET_DELETE_ANY', '1')):
        monkeypatch.setenv(k, v)
    for p in ('~/rvt-research', '~/rvt-research/write-lab', '~/src/savegate'): sys.path.insert(0, os.path.expanduser(p))
    from rvtballet import server
    from aiohttp.test_utils import TestClient, TestServer
    src = T + '/p.rte'; shutil.copy(B[0], src); h0 = hashlib.sha256(open(src, 'rb').read()).hexdigest()
    async def run():
        md = tempfile.mkdtemp(dir=T); models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
        async with TestClient(TestServer(server.make_app(models))) as c:
            await c.get('/api/m/m/saveinfo', timeout=3000)
            r = await c.post('/api/m/m/edit', json={'op': 'delete', 'eid': 5877}, timeout=3000); assert r.status == 200, await r.text()
            r = await c.post('/api/m/m/saveas', json={'dest': T + '/o.rte'}, timeout=3000); return r.status, await r.json()
    try:
        st, js = asyncio.run(run())
        assert st == 200, js.get('error', js)
        assert js['verify']['n_unexpected'] == 0
        assert sorted(e['eid'] for e in js['expectations'] if e['kind'] == 'absent') == [5877, 5878, 5880, 5881, 5882, 5883, 11869, 76453, 85450, 90792]
        assert hashlib.sha256(open(src, 'rb').read()).hexdigest() == h0
    finally:
        shutil.rmtree(T, ignore_errors=True)
