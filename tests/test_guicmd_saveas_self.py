"""c6x-guiedit: SAVEAS with the destination equal to the source file (typed in the command bar) must not overwrite when overwrite is off (default): refused, source bytes unchanged, no stray temp files."""
import os, sys, asyncio, tempfile, shutil, json, hashlib
_T = tempfile.mkdtemp(dir=os.environ.get('TMPDIR')); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
os.environ.pop('RVTBALLET_ALLOW_OVERWRITE', None)
os.environ['RVTBALLET_MOVE_ROOMBOUNDING'] = '1'      # the edit is only setup (the subject is SAVEAS onto self); the scene's column may bound its 1 room (guard 360f67e has its own tests)
json.dump({'rvt': {'2024': 'open'}}, open(_T + '/gate.json', 'w')); os.environ['SAVEGATE_GATE'] = _T + '/gate.json'
for p in (os.path.expanduser('~/rvt-research'), os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/src/savegate'), os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')): sys.path.insert(0, p)
F = os.path.expanduser('~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte'); sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
async def run():
    from rvtballet import server
    from aiohttp.test_utils import TestClient, TestServer
    d = tempfile.mkdtemp(dir=_T); src = d + '/p.rvt'; shutil.copy(F, src); h0 = sha(src); md = tempfile.mkdtemp(dir=_T); models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
    async with TestClient(TestServer(server.make_app(models))) as c:
        await c.get('/api/m/m/saveinfo')
        j = await (await c.post('/api/m/m/cmd', json={'line': 'move 1 0 0', 'eids': [301595]})).json(); assert j['ok'], j
        os.symlink(src, d + '/link.rvt'); os.link(src, d + '/hard.rvt')
        for dest in (d + '/link.rvt', d + '/hard.rvt', src, d + '/./p.rvt', d + '/sub/../p.rvt'):
            r = await c.post('/api/m/m/saveas', json={'dest': dest}); t = await r.text(); print(r.status, t[:160])
            assert r.status != 200, 'saveas onto the source succeeded with overwrite off'
            assert sha(src) == h0, 'source bytes changed'
        assert sorted(os.listdir(d)) == ['hard.rvt', 'link.rvt', 'p.rvt'], os.listdir(d)
    print('OK')
if not os.path.exists(F): print('skip'); sys.exit(0)
asyncio.run(run())
