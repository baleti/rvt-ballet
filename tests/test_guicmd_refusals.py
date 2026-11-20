"""c6x-guiedit: an unsupported-year model refuses every edit verb through the command bar route with a visible reason and records nothing."""
import os, sys, asyncio, tempfile, shutil, glob
_T = tempfile.mkdtemp(dir=os.environ.get('TMPDIR')); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
for p in (os.path.expanduser('~/src/savegate'), os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')): sys.path.insert(0, p)
F = sorted(glob.glob(os.path.expanduser('~/rvt-samples/2014_2_*.rvt')))
async def run():
    from rvtballet import server
    from aiohttp.test_utils import TestClient, TestServer
    src = _T + '/o.rvt'; shutil.copy(F[0], src); md = tempfile.mkdtemp(dir=_T); models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
    async with TestClient(TestServer(server.make_app(models))) as c:
        for line in ('move 1 0 0', 'rotate 10', 'set Mark X'):
            j = await (await c.post('/api/m/m/cmd', json={'line': line, 'eids': [1]})).json()
            assert j['ok'] is False and j['text'].startswith('refused') or 'not available' in j['text'], (line, j)
            print(line, '->', j['text'][:140])
        j = await (await c.post('/api/m/m/cmd', json={'line': 'pending', 'eids': []})).json(); assert j.get('n', 0) == 0, j
    print('OK')
if not F: print('skip'); sys.exit(0)
asyncio.run(run())
