"""c5x-opusyears queue 29/30/32: Revit 2020-2023 opted-in SAVE! (product path, Comments) under a hostile environment; Autodesk Construction template.
(a) write limit (RLIMIT_FSIZE below the file size = the full-disk error path) during SAVE! and SAVE AS: refused, source byte-identical, no temp / partial
    output, every listed backup equals the original, the next SAVE! works;
(b) source directory read-only: SAVE! refused, untouched;
(c) two processes SAVE! the same file at once with different values: the file afterwards is the original or exactly ONE complete edit (other elements
    unchanged), never a mix, at least one save succeeds, and the newest backup equals what the file was before that save.
HE_YEAR (default 2022)."""
import os, sys, glob, tempfile, shutil, hashlib, subprocess, signal, resource, stat, json
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, HERE)
sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]
Y = os.environ.get('HE_YEAR', '2022'); T = tempfile.mkdtemp(prefix='he_')
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', SAVEGATE_JOURNAL=T + '/j', SAVEGATE_CACHE=T + '/c')
for k in ('RVTBALLET_PRE2024_OPS', 'RVTBALLET_ALLOW_OVERWRITE'): os.environ.pop(k, None)
GATE = T + '/gate.json'; open(GATE, 'w').write('{"rvt": {"%s": "open"}}' % Y)
import rvt_params
from rvtballet import save, edit
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
g = lambda x: (x.get('params', x) if isinstance(x, dict) else {})
CHILD = r'''
import os, sys
sys.path.insert(0, %(here)r); sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]
from rvtballet import save, edit
src, eid, val, gate = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4]
ss = save.SaveSessions(save._import().Config(allow_overwrite=True, gate_file=gate))
save.add_edit(ss, 'm', src, edit.validate_op({'op': 'set_string', 'eid': eid, 'param': 'Comments', 'value': val}))
open(src + '.ready.' + val, 'w').close()
import time
while not os.path.exists(src + '.go'): time.sleep(0.05)
try: save.save_overwrite(ss, 'm', src); print('SAVED', val)
except Exception as e: print('REFUSED', val, type(e).__name__, str(e)[:120])
'''


def setup(name, f):
    d = os.path.join(T, name); os.makedirs(d); p = os.path.join(d, 'm' + os.path.splitext(f)[1]); shutil.copy(f, p); return d, p


def one(p, E, val, cfg_overwrite=True):
    ss = save.SaveSessions(save._import().Config(allow_overwrite=cfg_overwrite, gate_file=GATE))
    try:
        save.add_edit(ss, 'm', p, edit.validate_op({'op': 'set_string', 'eid': E, 'param': 'Comments', 'value': val})); return ss
    except Exception: [x.close() for x in ss.docs.values()]; raise


def test_hostile_env():
    fs = glob.glob(os.path.expanduser('~/rvt-research/corpus/%s/*Construction-DefaultMetric.rte' % Y))
    if not fs: print('skip: no %s template' % Y); return
    f = fs[0]; h0 = sha(f); P0 = rvt_params.params(f); E = next(e for e, x in sorted(P0.items()) if g(x).get('Comments') == '')
    def exact(p, val):
        P = rvt_params.params(p); assert g(P.get(E)).get('Comments') == val, ('readback', g(P.get(E)).get('Comments'), val)
        bad = [e for e in P0 if e != E and (e not in P or g(P0[e]) != g(P[e]))]; assert not bad, ('other elements changed', bad[:5])
    try:
        # (a) write limit
        for mode in ('overwrite', 'saveas'):
            d, p = setup('fs_' + mode, f); out = os.path.join(d, 'out' + os.path.splitext(f)[1]); ss = one(p, E, 'efbig')
            signal.signal(signal.SIGXFSZ, signal.SIG_IGN); resource.setrlimit(resource.RLIMIT_FSIZE, (os.path.getsize(p) // 2, resource.RLIM_INFINITY))
            try:
                if mode == 'overwrite': save.save_overwrite(ss, 'm', p)
                else: save.save_as(ss, 'm', p, out)
                err = None
            except Exception as e:
                err = type(e).__name__ + ' ' + str(e)[:90]
            finally: resource.setrlimit(resource.RLIMIT_FSIZE, (resource.RLIM_INFINITY, resource.RLIM_INFINITY)); [x.close() for x in ss.docs.values()]
            assert err, (mode, 'save reported success under a write limit')
            assert err.startswith('DiskError'), (mode, 'a full-disk write must be reported as DiskError (HTTP 507), not', err)
            assert sha(p) == h0, (mode, 'source changed by a failed save')
            left = [x for x in os.listdir(d) if x.endswith(('.tmp', '.part', '.sgtmp')) or x.startswith('out')]; assert not left, (mode, left)
            for b in save.backups(p): assert sha(b['path']) == h0, (mode, 'backup with wrong content listed', b)
            ss = one(p, E, 'after-efbig'); save.save_overwrite(ss, 'm', p); [x.close() for x in ss.docs.values()]; exact(p, 'after-efbig')
            print(Y, '(a) write limit', mode, 'refused:', err, '| next SAVE! ok')
        # (b) read-only directory
        d, p = setup('ro', f); ss = one(p, E, 'ro'); os.chmod(d, stat.S_IRUSR | stat.S_IXUSR)
        try:
            try: save.save_overwrite(ss, 'm', p); err = None
            except Exception as e: err = type(e).__name__ + ' ' + str(e)[:90]
        finally: os.chmod(d, stat.S_IRWXU); [x.close() for x in ss.docs.values()]
        assert err, 'SAVE! into a read-only directory reported success'
        assert sha(p) == h0 and sorted(os.listdir(d)) == [os.path.basename(p)], ('read-only dir: changed', os.listdir(d))
        print(Y, '(b) read-only dir refused:', err)
        # (c) two processes at once
        d, p = setup('conc', f); env = dict(os.environ)
        ps = [subprocess.Popen([sys.executable, '-c', CHILD % {'here': HERE}, p, str(E), v, GATE], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for v in ('procA', 'procB')]
        import time
        t0 = time.time()
        while not all(os.path.exists(p + '.ready.' + v) for v in ('procA', 'procB')):
            assert time.time() - t0 < 900 and all(x.poll() is None for x in ps), [x.communicate()[1][-400:] for x in ps if x.poll() is not None]
            time.sleep(0.2)
        open(p + '.go', 'w').close(); outs = [x.communicate(timeout=1800) for x in ps]
        res = [o[0].strip().splitlines()[-1] if o[0].strip() else 'CRASH ' + o[1][-200:] for o in outs]
        saved = [r.split()[1] for r in res if r.startswith('SAVED')]
        assert saved, ('neither concurrent SAVE! succeeded', res)
        assert len(saved) == 1, ('LOST UPDATE: both SAVE!s reported success, the later one overwrote the other from a stale load (expected Conflict)', res)
        h = sha(p); c = g(rvt_params.params(p).get(E)).get('Comments')
        assert c in saved, ('file holds a value no save reported', c, res)
        exact(p, c)
        print(Y, '(c) concurrent:', res, '-> file holds', c, 'exactly; backups', len(save.backups(p)))
        print('PASS hostile env', Y)
    finally: shutil.rmtree(T, ignore_errors=True)


if __name__ == '__main__': test_hostile_env()
