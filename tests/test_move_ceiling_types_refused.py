"""Moving a ceiling (opt-in class) or a roof/ceiling TYPE record is refused at the edit stage and nothing is written; a footprint/profile roof move is default-on since c7x-opusmoves 2026-11-24 (VM PASS 2024-2026) so it is not asserted here: source sha unchanged, no model left dirty. Synthetic 2026 write-lab roofs scene (local); skips without it."""
import os, sys, glob, asyncio, tempfile, hashlib, shutil
_T = tempfile.mkdtemp(); os.environ.update(SAVEGATE_JOURNAL=_T + '/j', SAVEGATE_CACHE=_T + '/c', RVT_BALLET_CACHE=_T + '/bc', RVT_CORE_CACHE=_T + '/cc', RVTBALLET_EDIT_BACKEND='rvtedit')
import atexit; atexit.register(shutil.rmtree, _T, True)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtballet import server
from rvtballet.edit import WL
sys.path.insert(0, WL); sys.path.insert(0, os.path.expanduser('~/rvt-research'))
S = (glob.glob(os.path.expanduser('~/rvt-research/write-lab/scenes/*/2026_writer_roofs2.rte')) or [None])[0]
if not S: print('skip'); sys.exit(0)
import rvt_params
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
async def main():
    pr = rvt_params.params(S); ids = [e for e, v in pr.items() if (('Roof' in v['class'] or 'Ceiling' in v['class']) and v['class'] != 'ProfileRoof')][:6]
    assert ids, 'scene has no ceiling/type records'
    from aiohttp.test_utils import TestClient, TestServer
    import aiohttp
    models = server.Models(); md = _T + '/m'; os.makedirs(md); cp = _T + '/copy.rte'; shutil.copy(S, cp); h0 = sha(cp)
    models.m['m'] = {'dir': md, 'name': 'f', 'src': cp}
    async with TestClient(TestServer(server.make_app(models)), timeout=aiohttp.ClientTimeout(total=None)) as c:
        for e in ids:
            r = await c.post('/api/m/m/edit', json={'op': 'move', 'eid': e, 'dx': 1.0, 'dy': 0.0, 'dz': 0.0}); t = await r.text()
            assert r.status != 200 and ('Revit-verified' in t or 'refused' in t) and 'needs the rvtedit backend' not in t, (e, r.status, t[:200])
            print(e, r.status, t[:120])
    assert sha(cp) == h0, 'source changed'
    print('ok: %d roof/ceiling non-roof-instance moves refused, source untouched' % len(ids))
asyncio.run(main())
