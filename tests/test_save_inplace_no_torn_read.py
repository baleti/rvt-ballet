"""A reader that re-reads the file in a loop during an in-place SAVE! must only ever see the old bytes or the new bytes (atomic replace),
never a partial file, and an fd opened before the save must keep reading the old bytes. Autodesk sample family 2026 (c3x-opusjudge 271:
13856 reads, 0 torn). Product path: server edit (set_string Comments) + save + restore."""
import os, sys, asyncio, tempfile, hashlib, shutil, json, threading, unittest
F = os.path.expanduser('~/rvt-samples/racbasicsamplefamily-2026.rfa')
sha = lambda b: hashlib.sha256(b).hexdigest()
@unittest.skipUnless(os.path.exists(F), 'Autodesk sample family 2026 absent')
class T(unittest.TestCase):
    def test_no_torn_read(self):
        T_ = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, T_, True)
        os.environ.update({'SAVEGATE_JOURNAL': T_ + '/j', 'SAVEGATE_CACHE': T_ + '/c', 'RVTBALLET_EDIT_BACKEND': 'rvtedit', 'RVTBALLET_ALLOW_OVERWRITE': '1', 'RVTBALLET_SNAPSHOT_CACHE': '0', 'SAVEGATE_GATE': T_ + '/gate.json'})
        json.dump({'rvt': {'2026': 'open'}}, open(T_ + '/gate.json', 'w'))
        sys.path[:0] = [os.path.expanduser('~/src/savegate'), os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')]
        from rvtballet import save, server
        from aiohttp.test_utils import TestClient, TestServer
        src = T_ + '/p.rfa'; shutil.copy(F, src); h0 = sha(open(src, 'rb').read())
        pr = save._read_params(open(src, 'rb').read())
        e, old = [(e, v['params']['Comments']) for e, v in sorted(pr.items()) if e >= 1000 and isinstance(v.get('params', {}).get('Comments'), str)][0]
        seen = {}; stop = [False]; held = open(src, 'rb'); self.addCleanup(held.close)
        def rd():
            while not stop[0]:
                with open(src, 'rb') as f: h = sha(f.read())
                seen[h] = seen.get(h, 0) + 1
        async def run():
            md = tempfile.mkdtemp(dir=T_); models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
            async with TestClient(TestServer(server.make_app(models))) as c:
                await c.get('/api/m/m/saveinfo')
                r = await c.post('/api/m/m/edit', json={'op': 'set_string', 'eid': e, 'param': 'Comments', 'value': 'TORN', 'match': old}); self.assertEqual(r.status, 200)
                th = threading.Thread(target=rd); th.start()
                try: r = await c.post('/api/m/m/save', json={}); self.assertEqual(r.status, 200, await r.text())
                finally: stop[0] = True; th.join()
                h1 = sha(open(src, 'rb').read()); self.assertNotEqual(h1, h0)
                self.assertEqual({k for k in seen if k not in (h0, h1)}, set(), 'torn/partial reads seen')
                self.assertGreater(sum(seen.values()), 10)
                self.assertEqual(sha(held.read()), h0, 'fd opened before the save no longer reads the original')
                r = await c.post('/api/m/m/restore', json={'n': 0, 'confirm': True}); self.assertEqual(r.status, 200)
                self.assertEqual(sha(open(src, 'rb').read()), h0)
        asyncio.run(run())
if __name__ == '__main__': unittest.main()
