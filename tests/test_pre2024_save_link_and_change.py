"""c5x-opusyears queue 31/33: Revit 2020-2023 opted-in SAVE! (Comments), Autodesk Construction template.
31: hard-linked source (two names, one inode): after SAVE! of one name, each name is either the original or the complete edit (never mixed), and the
    result is reported (the test prints which policy holds: link broken = other name keeps the original, or refused).
33: another program rewrites the file AFTER add_edit and BEFORE SAVE! (same size, one byte changed; and a touch with the same bytes): the changed case
    must be refused (Conflict) with the other program's bytes kept exactly; the touch-only case may save (content unchanged). HL_YEAR (default 2022)."""
import os, sys, glob, tempfile, shutil, hashlib
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, HERE)
sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]
Y = os.environ.get('HL_YEAR', '2022'); T = tempfile.mkdtemp(prefix='hl_')
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', SAVEGATE_JOURNAL=T + '/j', SAVEGATE_CACHE=T + '/c')
for k in ('RVTBALLET_PRE2024_OPS', 'RVTBALLET_ALLOW_OVERWRITE'): os.environ.pop(k, None)
GATE = T + '/gate.json'; open(GATE, 'w').write('{"rvt": {"%s": "open"}}' % Y)
import rvt_params
from rvtballet import save, edit
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
g = lambda x: (x.get('params', x) if isinstance(x, dict) else {})


def test_link_and_change():
    fs = glob.glob(os.path.expanduser('~/rvt-research/corpus/%s/*Construction-DefaultMetric.rte' % Y))
    if not fs: print('skip'); return
    f = fs[0]; h0 = sha(f); P0 = rvt_params.params(f); E = next(e for e, x in sorted(P0.items()) if g(x).get('Comments') == '')
    def state(p, val):
        if sha(p) == h0: return 'original'
        P = rvt_params.params(p); assert g(P.get(E)).get('Comments') == val, ('MIXED', p, g(P.get(E)).get('Comments'))
        assert not [e for e in P0 if e != E and (e not in P or g(P0[e]) != g(P[e]))], ('MIXED: others changed', p)
        return 'edited'
    def run(p, val, before_save=None):
        ss = save.SaveSessions(save._import().Config(allow_overwrite=True, gate_file=GATE))
        try:
            save.add_edit(ss, 'm', p, edit.validate_op({'op': 'set_string', 'eid': E, 'param': 'Comments', 'value': val}))
            if before_save: before_save()
            save.save_overwrite(ss, 'm', p); return 'saved'
        except Exception as e: return 'refused %s %s' % (type(e).__name__, str(e)[:100])
        finally: [x.close() for x in ss.docs.values()]
    try:
        # 31 hard link
        d = T + '/hl'; os.makedirs(d); a = d + '/a.rte'; b = d + '/b.rte'; shutil.copy(f, a); os.link(a, b)
        r = run(a, 'hardlink'); sa, sb = state(a, 'hardlink'), state(b, 'hardlink')
        print(Y, '31 hard link SAVE!:', r, '| saved name:', sa, '| other name:', sb, '| same inode after:', os.stat(a).st_ino == os.stat(b).st_ino)
        assert r.startswith('refused') or sa == 'edited', r
        if r.startswith('refused'): assert sa == sb == 'original'
        # 33 file changed between add_edit and SAVE!
        d = T + '/chg'; os.makedirs(d); p = d + '/m.rte'; shutil.copy(f, p)
        bs = bytearray(open(f, 'rb').read()); i = len(bs) - 1
        while bs[i] == 0: i -= 1
        bs[i] ^= 0x01; theirs = bytes(bs)
        def other(): open(p, 'r+b').write(theirs)
        r = run(p, 'changed', other); print(Y, '33 changed by another program:', r)
        assert r.startswith('refused Conflict'), ('a SAVE! over bytes another program wrote after the load must be a Conflict', r)
        assert open(p, 'rb').read() == theirs, 'the other program\'s bytes were not kept exactly'
        d = T + '/touch'; os.makedirs(d); p = d + '/m.rte'; shutil.copy(f, p)
        r = run(p, 'touched', lambda: os.utime(p, None)); print(Y, '33 touched only (same bytes):', r, '->', state(p, 'touched'))
        assert r == 'saved' or r.startswith('refused Conflict'), r
        print('PASS link/change', Y)
    finally: shutil.rmtree(T, ignore_errors=True)


if __name__ == '__main__': test_link_and_change()
