"""Backup directory (SAVEGATE_CACHE) is deleted between opening the model and the in-place SAVE!: the save must either recreate it and succeed with backup == original,
or refuse with the file untouched; never write the file without a backup."""
import os, sys, asyncio, tempfile, hashlib, shutil, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
RTE = os.path.expanduser('~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte')
_T = tempfile.mkdtemp(); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; BK = _T + '/bk'; os.environ['SAVEGATE_CACHE'] = BK; os.environ['SAVEGATE_BACKUPS'] = 'cache'
json.dump({'rvt': {'2024': 'open'}}, open(_T + '/gate.json', 'w')); os.environ['SAVEGATE_GATE'] = _T + '/gate.json'; os.environ['RVTBALLET_ALLOW_OVERWRITE'] = '1'
from rvtballet import server, save
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
async def run():
    from aiohttp.test_utils import TestClient, TestServer
    src = os.path.join(_T, 'a.rvt'); shutil.copy(RTE, src); h0 = sha(src)
    md = os.path.join(_T, 'm'); os.makedirs(md); models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
    async with TestClient(TestServer(server.make_app(models)), timeout=__import__('aiohttp').ClientTimeout(total=None)) as c:
        await c.get('/api/m/m/saveinfo'); os.makedirs(BK, exist_ok=True)
        j = await (await c.post('/api/m/m/edit', json={'op': 'set_string', 'eid': 24, 'value': 'vanish', 'match': ''})).json(); assert j['ok'], j
        shutil.rmtree(BK, ignore_errors=True)
        r = await c.post('/api/m/m/save', json={}); j = await r.json()
        if r.status == 200:
            assert j['backup'] and os.path.exists(j['backup']) and sha(j['backup']) == h0 and sha(src) != h0, j
            print('recreated backup dir, saved, backup == original')
        else:
            assert sha(src) == h0, 'refused but file changed'; print('refused', r.status, j.get('code'))
if save.SaveSessions().available and os.path.exists(RTE): asyncio.run(run())
print('OK')
