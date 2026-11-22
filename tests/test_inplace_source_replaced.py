"""In-place SAVE! after another program replaced the source file (different valid model, same path) while an edit was pending: must be REFUSED (or saved only as a result computed from the replacement), and the replacement must never be clobbered by output built from the old bytes. Autodesk-free: uses the local write-lab 2024 .rte samples (skips without them)."""
import os, sys, asyncio, tempfile, shutil, json, hashlib
_T = tempfile.mkdtemp(); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
os.environ['RVTBALLET_ALLOW_OVERWRITE'] = '1'; json.dump({'rvt': {'2024': 'open'}}, open(_T + '/gate.json', 'w')); os.environ['SAVEGATE_GATE'] = _T + '/gate.json'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
D = os.path.expanduser('~/rvt-research/write-lab/scenes/classtests/')
A, B = D + '2024_writer_cols2.rte', D + '2024_writer_floors.rte'
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
def test_replaced_source(same_size=False, mode='replace'):
    if not (os.path.exists(A) and os.path.exists(B)): import pytest; pytest.skip('local samples missing')
    from rvtballet import server
    from aiohttp.test_utils import TestClient, TestServer
    async def run():
        W = tempfile.mkdtemp(dir=_T); src = os.path.join(W, 'a.rvt'); shutil.copy(A, src); md = os.path.join(W, 'm'); os.makedirs(md); models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
        async with TestClient(TestServer(server.make_app(models))) as c:
            await c.get('/api/m/m/saveinfo'); r = await c.post('/api/m/m/edit', json={'op': 'set_string', 'eid': 281147, 'param': 'Comments', 'value': 'rep'}); assert r.status == 200, await r.text()
            tmp = src + '.swap'
            if same_size:   # same size, same mtime, one byte different (another program rewrote the file in place)
                st0 = os.stat(src); b = bytearray(open(src, 'rb').read()); b[len(b) // 2] ^= 0x10; open(tmp, 'wb').write(b); os.utime(tmp, ns=(st0.st_atime_ns, st0.st_mtime_ns))
            else: shutil.copy(B, tmp)
            if mode == 'delete': os.unlink(src); hb = None
            elif mode == 'rename': os.rename(src, src + '.moved'); hb = None
            else: os.replace(tmp, src); hb = sha(src)   # another program replaces the file
            r = await c.post('/api/m/m/save', json={'confirm': True}); j = await r.json(); return r.status, j, hb, src
    st, j, hb, src = asyncio.run(run())
    print('status', st, json.dumps(j)[:200])
    if hb is None:   # deleted or renamed away: nothing may reappear at the path
        assert st >= 400 and not os.path.exists(src), ('save recreated a deleted/renamed source', st, j); return
    assert st >= 400 and sha(src) == hb, ('stale output clobbered the replaced file or was accepted', st, j)
    assert not [f for d in os.listdir(_T) if os.path.isdir(os.path.join(_T, d)) for f in os.listdir(os.path.join(_T, d)) if 'sgtmp' in f or f.endswith('.part')]
def test_replaced_source_same_size_same_mtime(): test_replaced_source(True)
def test_deleted_source(): test_replaced_source(mode='delete')
def test_renamed_source(): test_replaced_source(mode='rename')
if __name__ == '__main__': test_replaced_source(); test_replaced_source_same_size_same_mtime(); test_deleted_source(); test_renamed_source(); print('OK')
