#!/usr/bin/env python3
"""rvtsave_inplace_damaged.py SRC MODE N SEED: in-place SAVE! (set_string Comments) on a DAMAGED private copy of SRC.
MODE trunc: N truncation points (header, mid, tail-4KB, ...); MODE flip: N single-byte flips at random offsets; MODE tiny: zero-length and 1-byte file.
Per trial: HTTP status of edit and save, whether the copy is byte-identical afterwards, leftover temp files in its dir. ESCAPE = save 200 on a damaged copy
(then the output is read back: flagged ESCAPE only if the file differs from the damaged input in more than the edit window is expected to; printed for judging).
Refused = copy identical to the damaged input. Autodesk samples / synthetic only; never run on client files except local copies, report aggregates only."""
import os, sys, asyncio, tempfile, shutil, hashlib, json, random, collections
_T = tempfile.mkdtemp(); os.environ.update(SAVEGATE_JOURNAL=_T + '/j', SAVEGATE_CACHE=_T + '/c', RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ALLOW_OVERWRITE='1', SAVEGATE_GATE=_T + '/gate.json')
if os.environ.get('XDEV'):  # journal + cache + backups on tmpfs, work dir on the disk: cross-device paths
    _X = tempfile.mkdtemp(dir='/dev/shm'); os.environ.update(SAVEGATE_JOURNAL=_X + '/j', SAVEGATE_CACHE=_X + '/c', SAVEGATE_BACKUPS='cache')
if os.environ.get('JFILE'):  # journal path is a regular file: journal cannot be created
    open(_T + '/jfile', 'w').write('x'); os.environ['SAVEGATE_JOURNAL'] = _T + '/jfile'
if os.environ.get('ROCACHE'):  # backups forced into a read-only cache dir
    os.makedirs(_T + '/rocache'); os.chmod(_T + '/rocache', 0o555); os.environ.update(SAVEGATE_CACHE=_T + '/rocache', SAVEGATE_BACKUPS='cache')
json.dump({'rvt': {str(y): 'open' for y in range(2015, 2030)}}, open(_T + '/gate.json', 'w'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
for p in (os.path.expanduser('~/rvt-research'), os.path.expanduser('~/rvt-research/write-lab')): sys.path.insert(0, p)
from rvtballet import server
import rvt_params
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
async def trial(eid, data, k, ro=None):
    from aiohttp.test_utils import TestClient, TestServer
    import aiohttp
    d = '%s/t%d' % (_T, k); os.makedirs(d); work = d + '/w.rvt'; open(work, 'wb').write(data); before = sha(work)
    real = None
    lockfd = None
    if ro == 'flock':
        import fcntl; lockfd = open(work, 'rb'); fcntl.flock(lockfd, fcntl.LOCK_EX)
    if ro == 'hard': os.link(work, d + '/other.rvt')
    if ro == 'link':
        real = d + '/real.rvt'; os.rename(work, real); os.symlink(real, work)
    if ro == 'file': os.chmod(work, 0o444)
    if ro == 'dir': os.chmod(d, 0o555)
    models = server.Models(); models.m['m'] = {'dir': d, 'name': 'a', 'src': work}; es = ss = None; code = ''
    import resource
    try:
        async with TestClient(TestServer(server.make_app(models))) as c:
            c.session._timeout = aiohttp.ClientTimeout(total=None)
            r = await c.get('/api/m/m/saveinfo')
            r = await c.post('/api/m/m/edit', json={'op': 'set_string', 'eid': eid, 'param': 'Comments', 'value': 'dmg %d' % k}); es = r.status
            if es == 200:
                if ro == 'fsize': resource.setrlimit(resource.RLIMIT_FSIZE, (len(data) // 2, resource.RLIM_INFINITY))
                r = await c.post('/api/m/m/save', json={}); ss = r.status; j = await r.json(); code = str(j.get('code') or '')
                if ss == 200 and os.environ.get('RESTORE'):
                    rr = await c.post('/api/m/m/restore', json={'n': 0, 'confirm': True}); print('  restore n=0 status %s identical_to_original %s' % (rr.status, sha(work) == before), flush=True)
            else: j = await r.json(); code = str(j.get('code') or '')
    except Exception as e: code = 'EXC ' + type(e).__name__
    if ro == 'fsize': resource.setrlimit(resource.RLIMIT_FSIZE, (resource.RLIM_INFINITY, resource.RLIM_INFINITY))
    left = [f for f in os.listdir(d) if f not in ('w.rvt', 'real.rvt', 'other.rvt') and not f.startswith('m')]
    same = sha(work) == before
    if ro == 'flock': print('  foreign flock held during save; target==orig %s' % same); lockfd.close()
    if ro == 'hard':
        b2 = open(work, 'rb').read(); print('  differing bytes work vs orig: %d' % (sum(x != y for x, y in zip(data, b2)) if len(b2) == len(data) else -1))
    if ro == 'hard': print('  hardlink: other==orig %s, work==orig %s, nlink work=%d' % (sha(d + '/other.rvt') == before, same, os.stat(work).st_nlink))
    if ro == 'link':
        a = data; b2 = open(real, 'rb').read(); nd = sum(x != y for x, y in zip(a, b2)) if len(a) == len(b2) else -1
        print('  differing bytes target vs orig: %d; extra files: %s' % (nd, [(f, os.path.getsize(d + '/' + f) == len(a)) for f in os.listdir(d) if f not in ('w.rvt', 'real.rvt')]))
    if ro == 'link': print('  link kept=%s target_size=%d (orig %d)' % (os.path.islink(work), os.path.getsize(real), len(data)))
    kind = 'ESCAPE?' if ss == 200 else ('refused' if same else 'REFUSED-BUT-CHANGED')
    os.chmod(d, 0o755)
    if ro != 'link': os.chmod(work, 0o644)
    shutil.rmtree(d, True)
    if os.environ.get('ROCACHE'): print('  rocache entries:', os.listdir(_T + '/rocache'))
    return '%s edit=%s save=%s %s same=%s leftover=%d' % (kind, es, ss, code, same, len(left)), kind
async def main(src, mode, n, seed):
    b = open(src, 'rb').read(); r = random.Random(seed)
    eid = [e for e, dd in rvt_params.params(src).items() if (dd.get('params', dd) if isinstance(dd, dict) else {}).get('Comments') == ''][0]
    if mode in ('rofile', 'rodir', 'link', 'fsize', 'hard', 'flock', 'plain'): cases = [b]
    elif mode == 'tiny': cases = [b'', b[:1]]
    elif mode == 'trunc': cases = [b[:int(len(b) * f)] for f in (0.001, 0.5, 0.999)] + [b[:-4096]] + [b[:r.randrange(1, len(b))] for _ in range(max(0, n - 4))]
    else:
        cases = []
        for _ in range(n):
            x = bytearray(b); x[r.randrange(len(x))] ^= 1 << r.randrange(8); cases.append(bytes(x))
    tot = collections.Counter()
    for k, data in enumerate(cases):
        line, kind = await trial(eid, data, k, {'rofile': 'file', 'rodir': 'dir', 'link': 'link', 'fsize': 'fsize', 'hard': 'hard', 'flock': 'flock', 'plain': 'plain'}.get(mode)); tot[kind] += 1; print(mode, k, len(data), line, flush=True)
    print('SUMMARY', mode, dict(tot))
asyncio.run(main(sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])))
