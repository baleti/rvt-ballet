"""c2x-rvtwrite item 183 (chained saves + restore of the middle backup): Int parameter (Use Annotation Scale) set via the gate save path on the Autodesk HVAC 2024 sample: saved with 0 unexpected diffs and a backup equal to the original, or refused with the file untouched. Needs INT_SRC or ~/c3x-tmp-port5/hvac2024.rvt (skips if absent).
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
        e = int(os.environ.get('INT_EID', '1441831')); prev = h0; backups = []; states = [h0]
        for v in (V0, V1, V0):      # value 0 changes the sample (stored 1), then back to 1, then 0 again: three real chained saves
            r = await c.post('/api/m/m/edit', json={'op': 'set_num', 'eid': e, 'param': PARAM, 'value': v, 'kind': 'Int'}); assert r.status == 200, await r.text()
            r = await c.post('/api/m/m/save', json={}); j = await r.json(); assert r.status == 200, (v, r.status, j.get('code'))
            assert j['verify']['n_unexpected'] == 0, j['verify']; assert j.get('backup') and sha(j['backup']) == prev, 'backup is not the file as it was before this save'
            backups.append(j['backup']); prev = sha(src); states.append(prev); print('chained save value', v, 'ok, 0 unexpected diffs, backup == previous state')
        assert len(set(states)) >= 3, 'chained saves produced identical states'
        async def restore_state(want):      # the API restores by number n (0 = newest); find the backup whose content is the wanted state (each restore adds a backup of the file it replaces)
            bl = await (await c.get('/api/m/m/backups')).json(); n = next(b['n'] for b in bl if sha(b['path']) == want)
            r = await c.post('/api/m/m/restore', json={'n': n, 'confirm': True}); assert r.status == 200, await r.text()
        await restore_state(states[1]); assert sha(src) == states[1], 'restore of the middle backup is not byte-identical to that state'
        await restore_state(h0); assert sha(src) == h0, 'restore of the first backup is not the original'
        # item 191: after restores the next edit+save must work on the RESTORED content (not a stale converted model): value 0 on the original (stored 1) is a real change again
        r = await c.post('/api/m/m/edit', json={'op': 'set_num', 'eid': e, 'param': PARAM, 'value': V0, 'kind': 'Int'}); assert r.status == 200, await r.text()
        r = await c.post('/api/m/m/save', json={}); j = await r.json(); assert r.status == 200, (r.status, j.get('code'), j.get('error')); assert j['verify']['n_unexpected'] == 0, j['verify']
        assert sha(j['backup']) == h0, 'save after restore did not back up the restored original'; assert sha(src) != h0, 'save after restore changed nothing'; print('save after restore: reproduces state 1 byte-for-byte:', sha(src) == states[1])
    assert sha(src) == states[1]; assert not [f for f in os.listdir(_T) if f.endswith(('.tmp', '.part'))]
    print('OK')
if not os.path.exists(SRC) or not save.SaveSessions().available: print('skip')
else: asyncio.run(run())
