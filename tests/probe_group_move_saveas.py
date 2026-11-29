"""c7x-opusmoves 2026-11-29 (queue 46): product SAVE AS of a model group move (opt-in RVTBALLET_ENABLE_GROUPMOVE=1) on a private copy of SRC
(default: the Revit-made 2024 twin base ~/c2x-diff/c7grpmv24c, group 301789). Prints EDIT/SAVEAS status + gate text, compares the saved bytes with
the edit-layer output (edit.apply_full) and asserts the source is untouched. Usage: probe_group_move_saveas.py [SRC EID [DX DY]]. The judge for a
PASS is still the Revit VM open."""
import os, sys, asyncio, tempfile, json, shutil, hashlib, glob
_T = tempfile.mkdtemp(dir=os.environ.get('TMPDIR')); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
os.environ['RVTBALLET_SNAPSHOT_CACHE'] = '0'; os.environ['RVTBALLET_ENABLE_GROUPMOVE'] = '1'; os.environ.pop('RVTBALLET_MOVE_ANY', None)
for p in (os.path.expanduser('~/rvt-research'), os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/src/savegate'), os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')): sys.path.insert(0, p)
_G = glob.glob(os.path.expanduser('~/c2x-diff/c7grpmv24c/base.*'))
ORIG = sys.argv[1] if len(sys.argv) > 1 else (_G[0] if _G else '/nonexistent'); EID = int(sys.argv[2]) if len(sys.argv) > 2 else 301789
DX, DY = (float(sys.argv[3]), float(sys.argv[4])) if len(sys.argv) > 4 else (1.0, 0.0)
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
async def run():
    from rvtballet import server, edit, segedit
    import aiohttp
    from aiohttp.test_utils import TestClient, TestServer
    yr = edit._src_year(ORIG); json.dump({'rvt': {str(yr): 'open'}}, open(_T + '/gate.json', 'w')); os.environ['SAVEGATE_GATE'] = _T + '/gate.json'
    TO = aiohttp.ClientTimeout(total=6000); ext = os.path.splitext(ORIG)[1]
    src = _T + '/p' + ext; shutil.copy(ORIG, src); h0 = sha(src)
    md = tempfile.mkdtemp(dir=_T); models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
    async with TestClient(TestServer(server.make_app(models))) as c:
        await c.get('/api/m/m/saveinfo', timeout=TO)
        r = await c.post('/api/m/m/edit', json={'op': 'move', 'eid': EID, 'dx': DX, 'dy': DY, 'dz': 0.0}, timeout=TO); print('EDIT', r.status, (await r.text())[:200])
        out = _T + '/o' + ext; r = await c.post('/api/m/m/saveas', json={'dest': out}, timeout=TO); st = r.status; print('SAVEAS', st, (await r.text())[:900].replace('\n', ' '), 'out_exists', os.path.exists(out))
    assert sha(src) == h0, 'original changed'
    if os.path.exists(out):
        ref, _ = edit.apply_full(open(ORIG, 'rb').read(), [edit.validate_op({'op': 'move', 'eid': EID, 'dx': DX, 'dy': DY, 'dz': 0.0})])
        print('BYTES product == edit layer:', open(out, 'rb').read() == ref, 'sha', sha(out)[:12])
        if os.environ.get('PROBE_KEEP'): shutil.copy(out, os.environ['PROBE_KEEP'])
    print('probe done, original untouched')
if not os.path.exists(ORIG): print('skip'); sys.exit(0)
asyncio.run(run())
