"""c4x-opusyears 162: Autodesk Snowdon Facades 2025, nested window parent 593281 (sub-instance 593282, hosted by wall 593279). Through the
product server edit layer (the step before SAVE!): delete parent, delete child, move parent and set_string Comments on the child must each
be refused with 400 and leave the original byte-identical. Edit-only (one model load, run alone, about 3 GB)."""
import os, sys, asyncio, tempfile, json, shutil, hashlib, glob
_T = tempfile.mkdtemp(dir=os.environ.get('TMPDIR')); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
os.environ['RVTBALLET_ALLOW_OVERWRITE'] = '1'; os.environ['RVTBALLET_SNAPSHOT_CACHE'] = '0'; os.environ['RVTBALLET_ENABLE_DELETE'] = '1'
json.dump({'rvt': {'2025': 'open'}}, open(_T + '/gate.json', 'w')); os.environ['SAVEGATE_GATE'] = _T + '/gate.json'
sys.path[:0] = [os.path.expanduser('~/src/savegate'), os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')]
_G = glob.glob(os.path.expanduser('~/rvt-research/corpus/2025/*Facades*.rvt')); ORIG = _G[0] if _G else '/nonexistent'
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
OPS = [({'op': 'delete', 'eid': 593281}, 'nested sub-instance'), ({'op': 'delete', 'eid': 593282}, 'still name'),
       ({'op': 'move', 'eid': 593281, 'dx': 1.0, 'dy': 0, 'dz': 0}, 'hosted by'),
       ({'op': 'set_string', 'eid': 593282, 'param': 'Comments', 'value': 'c4x162'}, 'not stored')]


async def run():
    from rvtballet import server
    from aiohttp.test_utils import TestClient, TestServer
    src = _T + '/p.rvt'; shutil.copy(ORIG, src); h0 = sha(src)
    md = tempfile.mkdtemp(dir=_T); models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
    async with TestClient(TestServer(server.make_app(models))) as c:
        await c.get('/api/m/m/saveinfo')
        for op, why in OPS:
            r = await c.post('/api/m/m/edit', json=op); t = await r.text()
            assert r.status == 400 and why in t, (op, r.status, t[:200])
        r = await c.get('/api/m/m/edits'); assert json.loads(await r.text()).get('ops') == [], 'a refused edit was queued'
    assert sha(src) == h0, 'refused edits changed the original'
    print('OK: 4/4 nested-assembly edits refused on 2025 Facades, original untouched')


def test_nested_refusals_2025():
    if not os.path.exists(ORIG): return
    asyncio.run(run())


if __name__ == '__main__': test_nested_refusals_2025()
