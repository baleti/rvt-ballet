"""c6x-guiedit: MOVE and ROTATE over EVERY element id of a scene (select-all, mixed classes): the command is accepted for all or refused for all (nothing pending after a refusal); if accepted, a save diffs without losing or adding elements."""
import os, sys, asyncio, tempfile, shutil, json, subprocess
_T = tempfile.mkdtemp(dir=os.environ.get('TMPDIR')); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
json.dump({'rvt': {'2024': 'open'}}, open(_T + '/gate.json', 'w')); os.environ['SAVEGATE_GATE'] = _T + '/gate.json'
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
for p in (os.path.expanduser('~/rvt-research'), os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/src/savegate'), HERE): sys.path.insert(0, p)
F = os.path.expanduser('~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte')
async def run():
    from rvtballet import server, save
    from aiohttp.test_utils import TestClient, TestServer
    src = _T + '/p.rvt'; shutil.copy(F, src); ids = sorted(save._read_params(open(src, 'rb').read())); print(len(ids), 'elements')
    md = tempfile.mkdtemp(dir=_T); models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
    async with TestClient(TestServer(server.make_app(models))) as c:
        await c.get('/api/m/m/saveinfo')
        j = await (await c.post('/api/m/m/cmd', json={'line': 'move 1 0 0', 'eids': ids})).json(); assert not j['ok'] and 'bad selection' in j['text'], j      # > 5000 ids: refused up front
        ids = ids[:4000]
        for line in ('move 1 0 0', 'rotate 15'):
            j = await (await c.post('/api/m/m/cmd', json={'line': line, 'eids': ids})).json(); print(line, '->', j['ok'], j['text'][:150])
            n = len((await (await c.get('/api/m/m/edits')).json())['ops']); assert n == (len(ids) if j['ok'] else 0), ('partial', n)
            if j['ok']:
                out = _T + '/o.rvt'; r = await c.post('/api/m/m/saveas', json={'dest': out}); t = await r.text(); print('saveas', r.status, t[:200])
                if r.status == 200:
                    d = subprocess.run([sys.executable, '-m', 'rvtballet', 'diff', src, out], capture_output=True, text=True, cwd=HERE); print(d.stdout[:200]); assert 'lost 0, new 0' in d.stdout
            await c.post('/api/m/m/cmd', json={'line': 'undo', 'eids': []})
            assert len((await (await c.get('/api/m/m/edits')).json())['ops']) == 0
    print('OK')
if not os.path.exists(F): print('skip'); sys.exit(0)
asyncio.run(run())
