"""c2x-rvtwrite 184: /restore with an unknown key (e.g. backup=<path>) used to be ignored and restored the NEWEST backup. It is now a 400 and nothing is restored. Synthetic: no model needed."""
import os, sys, asyncio, tempfile
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, HERE)
from rvtballet import server
async def run():
    from aiohttp.test_utils import TestClient, TestServer
    import aiohttp
    d = tempfile.mkdtemp(); models = server.Models(); models.m['m'] = {'dir': d, 'name': 'a', 'src': os.path.join(d, 'x.rvt')}
    async with TestClient(TestServer(server.make_app(models)), timeout=aiohttp.ClientTimeout(total=30)) as c:
        r = await c.post('/api/m/m/restore', json={'backup': '/some/old.rvt', 'confirm': True}); t = await r.text()
        assert r.status == 400 and 'unknown key' in t, (r.status, t)
        r = await c.post('/api/m/m/restore', json={'n': 0, 'confirm': True}); assert r.status != 400, 'valid body must pass the key check'
    print('OK')
asyncio.run(run())
