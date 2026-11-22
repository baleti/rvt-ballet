"""c2x-rvtwrite 2026-11-22 item 41: in-place SAVE! through the server path of set_string or move on one element (GRID_CLS default Grid, GRID_AGG min|max, GRID_CASES grid_string,grid_move, GRID_SRC): each case is refused with the file byte-identical, or saved with 0 unexpected diffs, backup == original, RESTORE byte-identical. Harness derived from test_save_cad_link.
Each case must either be refused (edit time or save time, file byte-identical) or saved with verify_diffs 0, a backup equal to the original, and the link instance / link symbol records otherwise unchanged; RESTORE brings the original back byte-identical."""
import os, sys, asyncio, tempfile, hashlib, shutil, json, sqlite3
_T = tempfile.mkdtemp(); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
os.environ['RVTBALLET_ALLOW_OVERWRITE'] = '1'; os.environ['RVTBALLET_ENABLE_DELETE'] = '1'; json.dump({'rvt': {'2024': 'open', '2026': 'open'}}, open(_T + '/gate.json', 'w')); os.environ['SAVEGATE_GATE'] = _T + '/gate.json'
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, HERE)
SRC = os.path.expanduser(os.environ.get('GRID_SRC') or '~/c2x-tmp/ip25/2024_43_Snowdon_Towers_Sample_Structural.rvt'); EID = 0      # CAD_SRC/CAD_EID: a Revit-made 2024 host (tools/rvt_diff_vm.py linkdwg) and its ImportInstance id
from rvtballet import server, save
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
async def run():
    from aiohttp.test_utils import TestClient, TestServer
    import aiohttp, subprocess
    src = os.path.join(_T, 'src.rvt'); shutil.copy(SRC, src); h0 = sha(src); md = os.path.join(_T, 'm'); os.makedirs(md)
    r = subprocess.run([os.path.join(HERE, 'rvt-ballet'), 'convert', src, _T + '/c0'], capture_output=True, text=True); assert r.returncode == 0, r.stderr[-300:]; db = sqlite3.connect(_T + '/c0/model.sqlite'); EID = db.execute("select id from el where cls=? order by id %s limit 1 offset ?" % ('desc' if os.environ.get('GRID_AGG') == 'max' else 'asc'), (os.environ.get('GRID_CLS', 'Grid'), int(os.environ.get('GRID_OFF', 0)))).fetchone()[0]; print('grid', EID); assert EID
    cases = [('grid_string', {'op': 'set_string', 'eid': EID, 'value': 'c2x inplace', 'match': ''}), ('grid_move', {'op': 'move', 'eid': EID, 'dx': 1.0})]
    if False: cases = [c for c in cases if c[0] in os.environ['CAD_ONLY'].split(',')]      # e.g. CAD_ONLY=cad_move_dz: one case per run (each save costs minutes on a loaded host)
    if os.environ.get('GRID_CASES'): cases = [c for c in cases if c[0] in os.environ['GRID_CASES'].split(',')]
    models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
    async with TestClient(TestServer(server.make_app(models)), timeout=aiohttp.ClientTimeout(total=None)) as c:
        await c.get('/api/m/m/saveinfo')
        import time; T0 = time.time()
        for name, op in cases:
            print('case', name, 'at', int(time.time() - T0), 's', flush=True)
            r = await c.post('/api/m/m/edit', json=op); j = await r.json()
            if r.status != 200: print(name, 'refused at edit', r.status, json.dumps(j)[:400]); assert sha(src) == h0; continue
            r = await c.post('/api/m/m/save', json={}); j = await r.json()
            if r.status != 200: print(name, 'refused at save', r.status, j.get('code')); assert sha(src) == h0, 'refused save changed the file'
            else:
                assert name != 'cad_rotate', 'rotate of a CAD link has no Revit-verified implementation and must be refused'
                print(name, 'saved, unexpected diffs', j['verify']['n_unexpected']); assert j['verify']['n_unexpected'] == 0 and j['verify']['objects_src'] == j['verify']['objects_out'], j['verify']
                assert j.get('backup') and sha(j['backup']) == h0, 'backup is not the original'; assert sha(src) != h0
                if os.environ.get('KEEP_DIR'): shutil.copy(src, os.path.join(os.environ['KEEP_DIR'], name + '.rvt'))
                r = await c.post('/api/m/m/restore', json={'backup': j['backup'], 'confirm': True}); assert r.status == 200, await r.text(); assert sha(src) == h0, 'restore not byte-identical'
            await c.post('/api/m/m/edit/undo', json={})
    assert sha(src) == h0; assert not [f for f in os.listdir(_T) if f.endswith(('.tmp', '.part'))]
    print('OK')
if not os.path.exists(SRC) or not save.SaveSessions().available: print('skip')
else: asyncio.run(run())
