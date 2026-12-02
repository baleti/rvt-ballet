"""Real Snowdon HVAC (RY_YEAR, default 2025): two in-place SAVE!s (Comments) then RESTORE of the newest backup gives the bytes before the second save and RESTORE of the older one the original, byte for byte; no other element changes. Offline (no VM); skips without the corpus sample."""
import os, sys, glob, tempfile, shutil, hashlib
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, HERE)
sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]
Y = os.environ.get('RY_YEAR', '2025'); T = tempfile.mkdtemp(prefix='pr_')
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', SAVEGATE_JOURNAL=T + '/j', SAVEGATE_CACHE=T + '/c')
for k in ('RVTBALLET_PRE2024_OPS', 'RVTBALLET_ALLOW_OVERWRITE'): os.environ.pop(k, None)
GATE = T + '/gate.json'; open(GATE, 'w').write('{"rvt": {"%s": "open"}}' % Y)
import rvt_params
from rvtballet import save, edit
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
g = lambda x: (x.get('params', x) if isinstance(x, dict) else {})


def test_paths_restore():
    fs = glob.glob(os.path.expanduser('~/rvt-research/corpus/%s/*Snowdon_Towers_Sample_HVAC.rvt' % Y))
    if not fs: print('skip'); return
    f = fs[0]; h0 = sha(f); P0 = rvt_params.params(f); E = next(e for e, x in sorted(P0.items()) if g(x).get('Comments') == '')
    def exact(p, val):
        P = rvt_params.params(p); assert g(P.get(E)).get('Comments') == val, (p, g(P.get(E)).get('Comments'), val)
        assert not [e for e in P0 if e != E and (e not in P or g(P0[e]) != g(P[e]))], ('others changed', p)
    def edit_save(src, val, dest=None):
        ss = save.SaveSessions(save._import().Config(allow_overwrite=True, gate_file=GATE))
        try:
            save.add_edit(ss, 'm', src, edit.validate_op({'op': 'set_string', 'eid': E, 'param': 'Comments', 'value': val}))
            return save.save_as(ss, 'm', src, dest) if dest else save.save_overwrite(ss, 'm', src)
        finally: [x.close() for x in ss.docs.values()]
    try:
        # 36 two saves, restore chain
        d = tempfile.mkdtemp(dir=T); src = d + '/r.rvt'; shutil.copy(f, src)
        edit_save(src, 'first'); h1 = sha(src); edit_save(src, 'second'); exact(src, 'second')
        bk = save.backups(src); hs = [sha(b['path']) for b in bk]
        assert h1 in hs and h0 in hs, ('backups do not hold both earlier versions', len(bk))
        for want in (h1, h0):
            i = hs.index(want); ss = save.SaveSessions(); save.restore_backup(ss, 'm', src, i); [x.close() for x in ss.docs.values()]
            assert sha(src) == want, ('restore not byte-identical', i)
            bk = save.backups(src); hs = [sha(b['path']) for b in bk]
        print(Y, '36 two SAVE!s then RESTORE newest -> before 2nd save, RESTORE oldest -> original: byte-identical (%d backups)' % len(bk))
        print('PASS paths/restore', Y)
    finally: shutil.rmtree(T, ignore_errors=True)


if __name__ == '__main__': test_paths_restore()
