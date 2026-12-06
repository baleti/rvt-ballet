"""c7x-opusmoves queue 170: SIGKILL during SAVE AS onto an EXISTING destination (overwrite: true). The destination must always hold
either its old bytes or the complete new output (never a partial or empty file), the source never changes, and after the kills a
normal SAVE AS still produces the reference bytes. Also: without overwrite the existing destination is refused (409) and untouched.
Autodesk 2024 template (local corpus copy); skips when absent. RVT_TEST_TIMEOUT=14400."""
import os, sys, subprocess, tempfile, hashlib, shutil, signal, time
SRC = os.path.expanduser('~/rvtfix/corpus/2024/71_Construction-DefaultMetric.rte')
if not os.path.exists(SRC): SRC = os.path.expanduser('~/rvt-research/corpus/2024/71_Construction-DefaultMetric.rte')
HERE = os.path.dirname(os.path.abspath(__file__))
CHILD = r'''
import os, sys, json, asyncio
T, src, out, ow = sys.argv[1:5]
os.environ['SAVEGATE_JOURNAL'] = T + '/j'; os.environ['SAVEGATE_CACHE'] = T + '/c'
json.dump({'rvt': {'2024': 'open'}}, open(T + '/gate.json', 'w')); os.environ['SAVEGATE_GATE'] = T + '/gate.json'
sys.path.insert(0, sys.argv[5])
from rvtballet import server
async def run():
    from aiohttp.test_utils import TestClient, TestServer
    md = T + '/m'; os.makedirs(md, exist_ok=True); models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
    async with TestClient(TestServer(server.make_app(models))) as c:
        await c.get('/api/m/m/saveinfo'); e = await c.post('/api/m/m/edit', json={'op': 'set_string', 'eid': 5877, 'field': 'DatumPlane.m_text', 'value': 'KillTest', 'match': 'T.O. Slab'}); assert e.status == 200, await e.text()
        r = await c.post('/api/m/m/saveas', json={'dest': out, 'overwrite': ow == '1', 'confirm': ow == '1'}); print('RC', r.status, (await r.text())[:400].replace(chr(10), ' '), flush=True)
asyncio.run(run())
'''
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()


def child(T, src, out, ow):
    return [sys.executable, '-c', CHILD, T, src, out, ow, os.path.join(HERE, '..')]


def test_sigkill_existing_dest():
    import pytest
    if not os.path.exists(SRC): pytest.skip('sample absent')
    T = tempfile.mkdtemp(); src = T + '/src.rte'; shutil.copy(SRC, src); h0 = sha(src); out = T + '/o.rte'; old = T + '/old.rte'
    try:
        b = bytearray(open(src, 'rb').read()); b[-1] ^= 0xFF; open(old, 'wb').write(b); hold = sha(old)      # the "other file" the user overwrites
        shutil.copy(old, out)
        p = subprocess.run(child(T, src, out, '0'), capture_output=True, text=True, timeout=3600)
        assert 'RC 409' in p.stdout and sha(out) == hold, ('existing destination not refused without overwrite', p.stdout[-200:], p.stderr[-300:])
        t0 = time.time(); ref = subprocess.run(child(T, src, out, '1'), capture_output=True, text=True, timeout=3600); dur = time.time() - t0
        assert 'RC 200' in ref.stdout, (ref.stdout[-200:], ref.stderr[-400:])
        href = sha(out); assert href not in (h0, hold), 'edit changed nothing'
        seen = []
        fr = [float(x) for x in os.environ.get('KILL_FRACTIONS', '0.05,0.2,0.4,0.6,0.75,0.85,0.9,0.95,0.98').split(',')]      # kill moments scale with the measured save time (a loaded host makes a save last minutes; fixed early times never reach the final rename)
        print('reference SAVE AS %.0f s' % dur, flush=True)
        for d in [round(f * dur, 1) for f in fr]:
            shutil.copy(old, out)
            p = subprocess.Popen(child(T, src, out, '1'), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try: p.wait(timeout=d); seen.append((d, 'finished'))
            except subprocess.TimeoutExpired: p.send_signal(signal.SIGKILL); p.wait(); seen.append((d, 'killed'))
            assert sha(src) == h0, ('source changed', d)
            assert os.path.isfile(out), ('ESCAPE: existing destination lost', d, seen)
            assert sha(out) in (hold, href), ('ESCAPE: partial destination', d, seen, os.path.getsize(out))
            seen[-1] += ('old' if sha(out) == hold else 'new',)
        shutil.copy(old, out)
        p = subprocess.run(child(T, src, out, '1'), capture_output=True, text=True, timeout=3600)
        assert 'RC 200' in p.stdout and sha(out) == href, ('resave failed', p.stdout[-200:], p.stderr[-300:])
        print('OK', seen)
    finally: shutil.rmtree(T, ignore_errors=True)


if __name__ == '__main__': test_sigkill_existing_dest()
