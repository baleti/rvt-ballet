"""c6x-rvtread 427 (edited variant of 426, Level 5877 renamed T.O. Slab -> KillTest): SIGKILL of the process during SAVE AS (kill moments spread over the run) never leaves a partial file at the requested destination (absent or complete = equal to the source copy), never changes the source, and a following SAVE AS to the same destination succeeds. Autodesk 2024 Construction template, no Revit needed."""
import os, sys, subprocess, tempfile, hashlib, shutil, time, signal
SRC = os.path.expanduser('~/rvtfix/corpus/2024/71_Construction-DefaultMetric.rte')
if not os.path.exists(SRC): SRC = os.path.expanduser('~/rvt-research/corpus/2024/71_Construction-DefaultMetric.rte')
HERE = os.path.dirname(os.path.abspath(__file__))
CHILD = r'''
import os, sys, json, asyncio
T, src, out = sys.argv[1:4]
os.environ['SAVEGATE_JOURNAL'] = T + '/j'; os.environ['SAVEGATE_CACHE'] = T + '/c'
json.dump({'rvt': {'2024': 'open'}}, open(T + '/gate.json', 'w')); os.environ['SAVEGATE_GATE'] = T + '/gate.json'
sys.path.insert(0, sys.argv[4])
from rvtballet import server
async def run():
    from aiohttp.test_utils import TestClient, TestServer
    md = T + '/m'; os.makedirs(md, exist_ok=True); models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
    async with TestClient(TestServer(server.make_app(models))) as c:
        await c.get('/api/m/m/saveinfo'); e = await c.post('/api/m/m/edit', json={'op': 'set_string', 'eid': 5877, 'field': 'DatumPlane.m_text', 'value': 'KillTest', 'match': 'T.O. Slab'}); assert e.status == 200, await e.text(); r = await c.post('/api/m/m/saveas', json={'dest': out}); print('RC', r.status, flush=True)
asyncio.run(run())
'''
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
def test_sigkill_edit():
    import pytest
    if not os.path.exists(SRC): pytest.skip('sample absent')
    T = tempfile.mkdtemp(); src = T + '/src.rte'; shutil.copy(SRC, src); h0 = sha(src); out = T + '/o.rte'
    try:
        ref = subprocess.run([sys.executable, '-c', CHILD, T, src, out, os.path.join(HERE, '..')], capture_output=True, text=True, timeout=600)
        assert 'RC 200' in ref.stdout, (ref.stdout[-200:], ref.stderr[-400:])
        href = sha(out); assert href != h0, 'edit changed nothing'; os.remove(out)
        seen = []
        for d in [float(x) for x in os.environ.get('KILL_TIMES', '0.5,1.5,3,5,8,12,17,23').split(',')]:
            if os.path.exists(out): os.remove(out)
            p = subprocess.Popen([sys.executable, '-c', CHILD, T, src, out, os.path.join(HERE, '..')], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try: p.wait(timeout=d); seen.append((d, 'finished'))
            except subprocess.TimeoutExpired: p.send_signal(signal.SIGKILL); p.wait(); seen.append((d, 'killed'))
            assert sha(src) == h0, ('source changed', d)
            assert (not os.path.exists(out)) or sha(out) == href, ('partial destination', d, seen)
        if os.path.exists(out): os.remove(out)
        p = subprocess.run([sys.executable, '-c', CHILD, T, src, out, os.path.join(HERE, '..')], capture_output=True, text=True, timeout=600)
        assert 'RC 200' in p.stdout and sha(out) == href, ('resave failed', p.stdout[-200:], p.stderr[-300:])
        print('OK', seen)
    finally: shutil.rmtree(T, ignore_errors=True)
if __name__ == '__main__': test_sigkill_edit()
