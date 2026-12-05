import os, sys, shutil, tempfile, asyncio
T = tempfile.mkdtemp(); os.environ.update(SAVEGATE_JOURNAL=T+'/j', SAVEGATE_CACHE=T+'/c', RVTBALLET_SNAPSHOT_CACHE=T+'/snap', RVTBALLET_EDIT_BACKEND='rvtedit')
HERE = os.path.expanduser('~/src/rvt-ballet'); sys.path.insert(0, '~/src/rvt-ballet')
for p in ('~/rvt-research', '~/rvt-research/write-lab', '~/src/savegate'): sys.path.insert(0, os.path.expanduser(p))
from rvtballet import server, save
RTE = os.path.expanduser('~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte'); K = os.path.expanduser('~/c2x-rm/keep74')
async def run():
    from aiohttp.test_utils import TestClient, TestServer
    src = T+'/src.rvt'; shutil.copy(RTE, src); md = T+'/m'; os.makedirs(md)
    models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
    async with TestClient(TestServer(server.make_app(models))) as c:
        await c.get('/api/m/m/saveinfo')
        for n, e, k, v, kind in (('dimstyle_sa', 297, 'Center Mark Size', 1.010498687664042, 'Double'), ('levattr_sa', 349, 'Symbol at End 1 Default', 1, 'Int')):
            r = await c.post('/api/m/m/edit', json={'op': 'set_num', 'eid': e, 'param': k, 'value': v, 'kind': kind}); print(n, 'edit', r.status)
            r = await c.post('/api/m/m/saveas', json={'dest': K+'/s74_%s.rvt' % n}); print(n, 'saveas', r.status, (await r.text())[:150])
            await c.post('/api/m/m/edit/undo')
asyncio.run(run()); shutil.copy(RTE, K+'/s74_control.rvt')
