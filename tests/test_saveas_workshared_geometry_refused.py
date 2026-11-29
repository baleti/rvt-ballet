"""q63 (c7x-opusmoves): viewer SAVE AS of a geometry edit (move) on a workshared model must be refused, nothing written.
Revit 2024 refuses the same move on the same file ("Can't obtain permission to edit the element: The Central Model is inaccessible", VM j109).
Synthetic workshared scene (rvt-research vg-scenes/2024_vg_worksets.rvt); skipped when absent."""
import asyncio, hashlib, os, sys, tempfile
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.expanduser('~/rvt-research/vg-scenes/2024_vg_worksets.rvt')
pytestmark = pytest.mark.skipif(not os.path.exists(SRC), reason='synthetic workshared scene absent')

def test_workshared_move_saveas_refused(monkeypatch):
    monkeypatch.setenv('RVTBALLET_EDIT_BACKEND', 'rvtedit'); monkeypatch.delenv('RVTBALLET_ALLOW_WORKSHARED', raising=False)
    import aiohttp
    from aiohttp.test_utils import TestClient, TestServer
    from rvtballet import server
    from rvtballet.editcli import build_op
    sha = hashlib.sha256(open(SRC, 'rb').read()).hexdigest(); out = os.path.join(tempfile.mkdtemp(), 'ws_move.rvt')
    async def run():
        models = server.Models(); models.m['m'] = {'dir': tempfile.mkdtemp(), 'name': os.path.basename(SRC), 'src': SRC}
        async with TestClient(TestServer(server.make_app(models)), timeout=aiohttp.ClientTimeout(total=None)) as c:
            si = await (await c.get('/api/m/m/saveinfo')).json(); assert si.get('workshared'), si
            r = await c.post('/api/m/m/edit', json=build_op('move', ['301567', '1', '0', '0'])); assert r.status == 200, await r.text()
            r = await c.post('/api/m/m/saveas', json={'dest': out}); return r.status, await r.text()
    st, body = asyncio.run(run())
    assert st == 409 and 'workshared' in body, (st, body[:500])
    assert not os.path.exists(out)
    assert hashlib.sha256(open(SRC, 'rb').read()).hexdigest() == sha
