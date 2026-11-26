"""c2x-rvtwrite item 173: Int parameter (Use Annotation Scale) set via the gate save path on the Autodesk HVAC 2024 sample: saved with 0 unexpected diffs and a backup equal to the original, or refused with the file untouched. Needs INT_SRC or ~/c3x-tmp-port5/hvac2024.rvt (skips if absent).
Each case must either be refused (edit time or save time, file byte-identical) or saved with verify_diffs 0, a backup equal to the original, and the link instance / link symbol records otherwise unchanged; RESTORE brings the original back byte-identical."""
import os, sys, asyncio, tempfile, hashlib, shutil, json, sqlite3
_T = tempfile.mkdtemp(); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
os.environ['RVTBALLET_ALLOW_OVERWRITE'] = '1'; os.environ['RVTBALLET_ENABLE_DELETE'] = '1'; json.dump({'rvt': {os.environ.get('INT_YEAR', '2024'): 'open'}}, open(_T + '/gate.json', 'w')); os.environ['SAVEGATE_GATE'] = _T + '/gate.json'
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, HERE)
SRC = os.path.expanduser(os.environ.get('INT_SRC', '~/c3x-tmp-port5/hvac2024.rvt'))      # Autodesk HVAC sample, Revit 2024
PARAM = os.environ.get('INT_PARAM', 'Use Annotation Scale'); V0 = int(os.environ.get('INT_V0', '0')); V1 = int(os.environ.get('INT_V1', '1'))      # defaults: 2024 HVAC; 2026: INT_SRC=hvac2026 INT_YEAR=2026 INT_EID=83198 INT_PARAM='Define Thermal Properties by' INT_V0=1 INT_V1=2
from rvtballet import server, save
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
async def run():
    from aiohttp.test_utils import TestClient, TestServer
    import aiohttp, subprocess
    src = os.path.join(_T, 'src.rvt'); shutil.copy(SRC, src); h0 = sha(src); md = os.path.join(_T, 'm'); os.makedirs(md)
    r = subprocess.run([os.path.join(HERE, 'rvt-ballet'), 'convert', src, _T + '/c0'], capture_output=True, text=True); assert r.returncode == 0, r.stderr[-300:]
    db = sqlite3.connect(_T + '/c0/model.sqlite')
    cand = [x[0] for x in db.execute("select id from el where cls in ('DimensionType','SpotDimensionType','TextNoteType','AnnotationSymbolType','FamilySymbol') order by id limit 1")]
    cases = []
    models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
    async with TestClient(TestServer(server.make_app(models)), timeout=aiohttp.ClientTimeout(total=None)) as c:
        await c.get('/api/m/m/saveinfo')
        for e in [int(os.environ.get('INT_EID', '1441831'))]:      # an HVAC 2024 element that stores Use Annotation Scale (found with a trace scan)
            r = await c.post('/api/m/m/edit', json={'op': 'set_num', 'eid': e, 'param': PARAM, 'value': V0, 'kind': 'Int'}); await c.post('/api/m/m/edit/undo', json={})
            if r.status == 200: cases = [('int_a', {'op': 'set_num', 'eid': e, 'param': PARAM, 'value': V0, 'kind': 'Int'}), ('int_b', {'op': 'set_num', 'eid': e, 'param': PARAM, 'value': V1, 'kind': 'Int'})]; print('eid', e); break
        assert cases, 'no element accepts the Int edit'
        for name, op in cases:
            r = await c.post('/api/m/m/edit', json=op); j = await r.json()
            if r.status != 200: print(name, 'refused at edit', r.status, j.get('code') or j.get('error', '')[:80]); assert sha(src) == h0; continue
            r = await c.post('/api/m/m/save', json={}); j = await r.json()
            if r.status != 200: print(name, 'refused at save', r.status, j.get('code')); assert sha(src) == h0, 'refused save changed the file'
            else:
                print(name, 'saved, unexpected diffs', j['verify']['n_unexpected']); assert j['verify']['n_unexpected'] == 0 and j['verify']['objects_src'] == j['verify']['objects_out'], j['verify']
                assert j.get('backup') and sha(j['backup']) == h0, 'backup is not the original'; assert sha(src) != h0
                if os.environ.get('KEEP_DIR'): shutil.copy(src, os.path.join(os.environ['KEEP_DIR'], name + '.rvt'))
                r = await c.post('/api/m/m/restore', json={'backup': j['backup'], 'confirm': True}); assert r.status == 200, await r.text(); assert sha(src) == h0, 'restore not byte-identical'
            await c.post('/api/m/m/edit/undo', json={})
    assert sha(src) == h0; assert not [f for f in os.listdir(_T) if f.endswith(('.tmp', '.part'))]
    print('OK')
if not os.path.exists(SRC) or not save.SaveSessions().available: print('skip')
else: asyncio.run(run())
