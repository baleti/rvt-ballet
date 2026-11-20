"""c6x-guiedit: SET with odd text values through the command route: NUL, emoji (outside BMP), 5000 chars, lone surrogate are refused with a reason and record nothing; a normal accented value is accepted and a save reads back exactly it."""
import os, sys, asyncio, tempfile, shutil, json
_T = tempfile.mkdtemp(dir=os.environ.get('TMPDIR')); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
json.dump({'rvt': {'2024': 'open'}}, open(_T + '/gate.json', 'w')); os.environ['SAVEGATE_GATE'] = _T + '/gate.json'
for p in (os.path.expanduser('~/rvt-research'), os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/src/savegate'), os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')): sys.path.insert(0, p)
F = os.path.expanduser('~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte'); EID = 24
async def run():
    from rvtballet import server, save
    from aiohttp.test_utils import TestClient, TestServer
    src = _T + '/p.rvt'; shutil.copy(F, src); md = tempfile.mkdtemp(dir=_T); models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
    async with TestClient(TestServer(server.make_app(models))) as c:
        await c.get('/api/m/m/saveinfo')
        cmd = lambda line: c.post('/api/m/m/cmd', json={'line': line, 'eids': [EID]})
        pend = lambda: c.get('/api/m/m/edits')
        for name, v in (('nul', 'a\x00b'), ('emoji', 'x\U0001F600'), ('long', 'y' * 5000), ('surrogate', 'z\ud800')):
            try: r = await cmd('set Mark "%s"' % v)
            except Exception as e: print(name, 'client could not even send:', type(e).__name__); continue
            j = await r.json(); assert not j['ok'], (name, j); print(name, 'refused:', j['text'][:90])
            assert len((await (await pend()).json())['ops']) == 0, 'refused SET left a pending op'
        j = await (await cmd('set Mark "Café ü 12"')).json(); assert j['ok'], j
        out = _T + '/o.rvt'; r = await c.post('/api/m/m/saveas', json={'dest': out}); t = await r.text(); assert r.status == 200, t
        got = save._read_params(open(out, 'rb').read())[EID]['params'].get('Mark'); assert got == 'Café ü 12', repr(got)
    print('OK')
if not os.path.exists(F): print('skip'); sys.exit(0)
asyncio.run(run())
