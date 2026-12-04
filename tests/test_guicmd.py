"""c6x-guiedit: command-bar edit verbs. Parser unit tests (units, bad input, refusal text) and an end to end run on the synthetic 2024 write-lab columns scene:
MOVE 1 ft through /api/m/m/cmd, SAVEAS a new file, `rvt-ballet diff` reports exactly one changed element, the original is untouched."""
import os, sys, asyncio, tempfile, json, shutil, hashlib, glob, subprocess
_T = tempfile.mkdtemp(dir=os.environ.get('TMPDIR')); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
os.environ.setdefault('RVTBALLET_ROOMBOUND_WITH_ROOMS', '1'); os.environ.setdefault('RVTBALLET_MOVE_ROOMBOUNDING', '1')      # research bypass: cols2 has 1 room, the column move is otherwise refused (stale test, c2x-rvtwrite2)
os.environ['RVTBALLET_SNAPSHOT_CACHE'] = '0'; os.environ.pop('RVTBALLET_ENABLE_DELETE', None)
json.dump({'rvt': {'2024': 'open'}}, open(_T + '/gate.json', 'w')); os.environ['SAVEGATE_GATE'] = _T + '/gate.json'
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
for p in (os.path.expanduser('~/rvt-research'), os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/src/savegate'), HERE): sys.path.insert(0, p)
ORIG = os.path.expanduser('~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte'); EID = 301595      # synthetic write-lab scene, a placed column (the HVAC sample's elements are MEP-connected and the move guard refuses them)
if os.environ.get('GUICMD_E2E') == 'set': EID = 24      # element that stores a Mark string
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()

MODE = os.environ.get('GUICMD_E2E', 'move')
def parser():
    from rvtballet import guicmd as g
    near = lambda a, b: abs(a - b) < 1e-9
    v, ops, _ = g.parse('/move 1 2 3', [7]); assert v == 'move' and ops == [{'op': 'move', 'eid': 7, 'dx': 1.0, 'dy': 2.0, 'dz': 3.0}], ops
    ops = g.parse('MV 1000 0 0 mm', [7, 8])[1]; assert len(ops) == 2 and near(ops[0]['dx'], 1000 / 304.8)
    assert near(g.parse('move 1m', [1])[1][0]['dx'], 1 / 0.3048) and near(g.parse('move 6in 0 0', [1])[1][0]['dx'], 0.5)
    assert near(g.parse('move 1,0,0 ft', [1])[1][0]['dx'], 1.0)
    assert g.parse('ro 30', [1])[1] == [{'op': 'rotate', 'eid': 1, 'deg': 30.0}]
    sn = g.parse('set Mark 12', [1])[1][0]; assert sn['op'] == 'set_num' and sn['fallback']['op'] == 'set_string'
    assert g.parse('set "Type Mark" "A 1"', [1])[1][0] == {'op': 'set_string', 'eid': 1, 'param': 'Type Mark', 'value': 'A 1'}
    assert g.parse('set Comments "12"', [1])[1][0]['op'] == 'set_string'      # quoted value is always text
    assert g.verb_of(':undo') == 'undo' and g.verb_of('fit') is None
    bad = {'move': 'needs numbers', 'move abc': 'not a number', 'move 1 2 3 4': 'at most 3', 'move 1 2 3 parsec': 'at most 3', 'move 99999 0 0': 'refused',
           'move nan 0 0': 'not a number', 'rotate x': 'ROTATE <degrees>', 'rotate 400': 'at most 360', 'set Mark': 'SET <Parameter>', 'delete 5': 'no arguments',
           'delete': 'experimental', 'undo 3': 'no arguments', 'saveas': 'SAVEAS <absolute path'}
    for line, want in bad.items():
        try: g.parse(line, [1]); raise SystemExit('FAIL accepted: ' + line)
        except g.CmdError as e: assert want in str(e), (line, str(e))
    try: g.parse('move 1 0 0', []); raise SystemExit('FAIL: no selection accepted')
    except g.CmdError as e: assert 'select something' in str(e)
    class E: ops = []
    class S:
        available = True; info = lambda self, m, s: {'open': True}; edits = lambda self, m: E()
    class M:
        got = None
        @staticmethod
        def add_edits(ss, mid, src, ops): M.got = ops; return {'n': len(ops)}
    from rvtballet import edit as _ed; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
    r = g.handle(S(), M, 'm', '/x', {'line': 'move 1 0 0', 'eids': [5, 5, 6, 5]}); assert r['ok'] and [o['eid'] for o in M.got] == [5, 6], (r, M.got)      # duplicate ids apply once
    for bad in ([True], ['5'], [1.5]): assert not g.handle(S(), M, 'm', '/x', {'line': 'move 1 0 0', 'eids': bad})['ok']
    print('parser OK')

async def e2e():
    from rvtballet import server
    import aiohttp
    from aiohttp.test_utils import TestClient, TestServer
    TO = aiohttp.ClientTimeout(total=6000)
    src = _T + '/p' + os.path.splitext(ORIG)[1]; shutil.copy(ORIG, src); h0 = sha(src)
    md = tempfile.mkdtemp(dir=_T); models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': src}
    async with TestClient(TestServer(server.make_app(models))) as c:
        await c.get('/api/m/m/saveinfo', timeout=TO)
        cmd = lambda line, eids=(EID,): c.post('/api/m/m/cmd', json={'line': line, 'eids': list(eids)}, timeout=TO)
        j = await (await cmd('delete')).json(); assert not j['ok'] and 'experimental' in j['text'], j      # refusals are visible
        j = await (await cmd('undo')).json(); assert not j['ok'] and 'no pending' in j['text'], j
        if MODE == 'move':
            j = await (await cmd('mv 304.8 0 0 mm')).json(); assert j['ok'] and j['n'] == 1, j
            j = await (await cmd('pending')).json(); assert j['n'] == 1 and j['ops'][0]['op'] == 'move' and abs(j['ops'][0]['dx'] - 1.0) < 1e-9, j
        elif MODE == 'rotate':
            j = await (await cmd('ro 30')).json(); assert j['ok'] and j['n'] == 1, j
        else:
            j = await (await cmd('set Mark "GUI-7"')).json(); assert j['ok'] and j['n'] == 1, j
        j = await (await cmd('move 1 0 0', [2147000000])).json(); assert not j['ok'], j
        j = await (await cmd('move 1 0 0', [EID, 2147000000])).json(); assert not j['ok'], j      # mixed selection: one bad id refuses the whole command
        j = await (await cmd('rotate 10', [2147000000, EID])).json(); assert not j['ok'], j
        if MODE == 'move': j = await (await cmd('move 1 0 0', [301592, EID])).json(); print('mixed real selection ->', j['ok'], j['text'][:110]); n1 = (await (await cmd('pending')).json())['n']; assert n1 == (3 if j['ok'] else 1), ('all or none broken', n1, j)
        if MODE == 'move' and j['ok']:
            u = await (await cmd('undo')).json(); assert u['ok'] and u['n'] == 1, ('UNDO must remove the whole 2-element command', u)      # back to the single pending move
        j = await (await cmd('pending')).json(); assert j['n'] == 1, 'refused edit must record nothing'
        out = _T + '/o' + os.path.splitext(ORIG)[1]; j = await (await cmd('saveas ' + out)).json(); assert j.get('client') == 'saveas' and j['text'] == out, j
        r = await c.post('/api/m/m/saveas', json={'dest': out}, timeout=TO); t = await r.text(); assert r.status == 200, t
    assert sha(src) == h0, 'original changed'
    if os.environ.get('GUICMD_KEEP'): os.makedirs(os.environ['GUICMD_KEEP'], exist_ok=True); shutil.copy(out, os.path.join(os.environ['GUICMD_KEEP'], 'guicmd_%s%s' % (MODE, os.path.splitext(ORIG)[1])))      # for the VM oracle
    d = subprocess.run([sys.executable, '-m', 'rvtballet', 'diff', src, out], capture_output=True, text=True, cwd=HERE); print(d.stdout[-600:], d.stderr[-300:])
    if MODE == 'set': assert 'lost 0, new 0, changed 0' in d.stdout and sha(out) != h0, 'string edit: output must differ, no element lost, added or moved'      # a string parameter is not a bbox change
    else: assert 'lost 0, new 0, changed 1 (%d' % EID in d.stdout, 'diff is not exactly the one edited element'
    print('e2e OK (diff output above: expect exactly one element changed)')

if __name__ == '__main__':
    parser()
    if not os.path.exists(ORIG): print('skip e2e: no 2024 columns scene'); sys.exit(0)
    asyncio.run(e2e())
