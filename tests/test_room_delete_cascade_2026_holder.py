"""Room delete cascade (RVTBALLET_DELETE_ROOM_CASCADE=1) on Revit 2026: the plan holder is AllPlanTopologies 441 and the cascade removes its
PlanTopology entry exactly as Revit's own delete does (twin ~/c2x-diff/opus_delroom26: room 303693 + LevelRoomPlan 303694 removed, holder 441
loses that entry). The save path must DECLARE the holder: before, the gate refused with 3 undeclared changes on el:441 (changed, header_list,
record_identity). Base = Revit-made 2026 file (Autodesk Construction template + room, made in the offline VM); skipped when absent."""
import os, sys, asyncio, tempfile, json, shutil, hashlib, pytest
BASE = os.path.expanduser('~/c2x-diff/opus_delroom26/base.rte')
pytestmark = pytest.mark.skipif(not os.path.exists(BASE), reason='Revit-made 2026 room base not present')

def test_cascade_declares_plan_holder(monkeypatch):
    T = tempfile.mkdtemp()
    json.dump({'rvt': {'2026': 'open'}}, open(T + '/gate.json', 'w'))
    for k, v in (('SAVEGATE_JOURNAL', T + '/j'), ('SAVEGATE_CACHE', T + '/c'), ('SAVEGATE_GATE', T + '/gate.json'), ('RVTBALLET_EDIT_BACKEND', 'rvtedit'),
                 ('RVTBALLET_SNAPSHOT_CACHE', '0'), ('RVTBALLET_DELETE_ROOM_CASCADE', '1'), ('RVTBALLET_ENABLE_DELETE', '1'), ('RVTBALLET_DELETE_ANY', '1')):
        monkeypatch.setenv(k, v)
    for p in ('~/rvt-research', '~/rvt-research/write-lab', '~/src/savegate'): sys.path.insert(0, os.path.expanduser(p))
    from rvtballet import server
    from aiohttp.test_utils import TestClient, TestServer
    src = T + '/p.rte'; shutil.copy(BASE, src); h0 = hashlib.sha256(open(src, 'rb').read()).hexdigest()
    async def run():
        md = tempfile.mkdtemp(dir=T); models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
        async with TestClient(TestServer(server.make_app(models))) as c:
            await c.get('/api/m/m/saveinfo')
            r = await c.post('/api/m/m/edit', json={'op': 'delete', 'eid': 303693}); assert r.status == 200, await r.text()
            r = await c.post('/api/m/m/saveas', json={'dest': T + '/o.rte'}); return r.status, await r.json()
    st, js = asyncio.run(run())
    try:
        assert st == 200, js.get('error', js)
        assert js['verify']['n_unexpected'] == 0
        assert sorted(e['eid'] for e in js['expectations'] if e['kind'] == 'absent') == [303693, 303694]
        assert hashlib.sha256(open(src, 'rb').read()).hexdigest() == h0
    finally:
        shutil.rmtree(T, ignore_errors=True)
