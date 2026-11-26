"""Variant of test_pre2024_kill_edit_phase.py: the kill is aimed by MARKER, not by a time fraction. KILL_DELAYS are seconds AFTER the child prints "PH edited", i.e. inside the SAVE! verify/backup/write stage, independent of host load. (original doc follows) c5x-opusyears queue 12: SIGKILL at timed points over the WHOLE opted-in Revit 2020-2023 SAVE! (doc open, add_edit, apply, verify, write),
not only at savegate steps (test_save_crash_edit.py hooks those). Invariants after every kill: the source is byte-identical to the original or is
the complete edit (Comments readback exact, every other element unchanged), never a mix; a following normal SAVE! works; temp files left in the
source dir and in TMPDIR are counted (stale files from killed runs must not pile up next to the user's model). Autodesk template only.
KILL_YEAR (default 2022), KILL_FRACS (comma list of fractions of the measured full-run time)."""
import os, sys, glob, tempfile, shutil, hashlib, subprocess, signal, time, json
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
Y = os.environ.get('KILL_YEAR', '2022')
FRACS = [float(x) for x in os.environ.get('KILL_DELAYS', '1,10,30,60,90,110').split(',')]
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
CHILD = r'''
import os, sys
sys.path.insert(0, %(here)r)
sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]
from rvtballet import save, edit
src, eid, val = sys.argv[1], int(sys.argv[2]), sys.argv[3]
ss = save.SaveSessions(save._import().Config(allow_overwrite=True, gate_file=os.environ['KT_GATE']))
print('PH open', flush=True)
save.add_edit(ss, 'm', src, edit.validate_op({'op': 'set_string', 'eid': eid, 'param': 'Comments', 'value': val}))
print('PH edited', flush=True)
save.save_overwrite(ss, 'm', src)
print('PH saved', flush=True)
'''


def test_kill_edit_phase():
    fs = glob.glob(os.path.expanduser('~/rvt-research/corpus/%s/%s' % (Y, os.environ.get('KILL_GLOB', '*Construction-DefaultMetric.rte'))))
    if not fs: print('skip: no %s template' % Y); return
    T = tempfile.mkdtemp(prefix='kt_'); TMP = T + '/tmp'; os.makedirs(TMP)
    env = dict(os.environ, RVTBALLET_EDIT_BACKEND='rvtedit', SAVEGATE_JOURNAL=T + '/j', SAVEGATE_CACHE=T + '/c', KT_GATE=T + '/gate.json', TMPDIR=TMP)
    for k in ('RVTBALLET_PRE2024_OPS', 'RVTBALLET_ALLOW_OVERWRITE'): env.pop(k, None)
    open(env['KT_GATE'], 'w').write('{"rvt": {"%s": "open"}}' % Y)
    sys.path.insert(0, HERE); sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]
    import rvt_params
    g = lambda x: (x.get('params', x) if isinstance(x, dict) else {})
    P0 = rvt_params.params(fs[0]); E = next(e for e, x in sorted(P0.items()) if g(x).get('Comments') == '')
    h0 = sha(fs[0])

    def child(src, val, kill_at=None):
        p = subprocess.Popen([sys.executable, '-c', CHILD % {'here': HERE}, src, str(E), val], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        t0 = time.time()
        if kill_at is None: out, err = p.communicate(timeout=1800); return p.returncode, out, err, time.time() - t0
        import threading
        seen = []
        def watch():
            for line in p.stdout:
                seen.append(line)
                if line.startswith('PH edited'): ev.set()
        ev = threading.Event(); th = threading.Thread(target=watch, daemon=True); th.start()
        if ev.wait(timeout=1800) and p.poll() is None:
            time.sleep(kill_at)
            if p.poll() is None: p.send_signal(signal.SIGKILL)
        p.wait(); th.join(5); err = p.stderr.read(); out = ''.join(seen)
        return p.returncode, out, err, time.time() - t0

    def check(src, val):
        h = sha(src)
        if h == h0: return 'original'
        P = rvt_params.params(src); c = g(P.get(E)).get('Comments')
        assert c == val, ('MIXED: file changed but the edit is not complete', c)
        bad = [e for e in P0 if e != E and (e not in P or g(P0[e]) != g(P[e]))]; assert not bad, ('MIXED: other elements changed', bad[:5])
        return 'edited'

    try:
        d = T + '/full'; os.makedirs(d); src = d + '/s.rte'; shutil.copy(fs[0], src)
        rc, out, err, dur = child(src, 'kill-test')
        assert rc == 0 and 'PH saved' in out, ('baseline SAVE! failed', rc, err[-500:])
        assert check(src, 'kill-test') == 'edited'
        base_left = sorted(os.listdir(TMP)); print(Y, 'baseline SAVE! %.1fs, TMPDIR entries after a clean save: %d' % (dur, len(base_left)))
        res = []
        for f in FRACS:
            d = T + '/k%03d' % int(f * 1000); os.makedirs(d); src = d + '/s.rte'; shutil.copy(fs[0], src)
            before = set(os.listdir(TMP))
            rc, out, err, _ = child(src, 'kill-test', kill_at=f)
            ph = ([l for l in out.splitlines() if l.startswith('PH ')] or ['PH start'])[-1][3:]
            st = check(src, 'kill-test') if rc == -signal.SIGKILL else ('finished' if rc == 0 else 'error')
            if rc == 0: st = check(src, 'kill-test')
            if rc == 1 and (('TooBig' in err and 'nothing was written' in err) or ('GroupOrOption' in err and 'file was not touched' in err)):   # memory guard refused on a loaded host: correct, the source must stay byte-identical
                assert sha(src) == sha(fs[0]), ('guard refusal changed the source', f)
                res.append({'frac': f, 'phase': 'refused_toobig', 'state': 'original'}); print(' ', json.dumps(res[-1])); continue
            assert rc in (0, -signal.SIGKILL), ('child failed by itself', rc, err[-500:])
            side = [x for x in os.listdir(d) if x != 's.rte']
            tmp_new = sorted(set(os.listdir(TMP)) - before)
            # the next normal SAVE! must work and leave the complete new edit
            pre2 = sha(src)
            rc2, out2, err2, _ = child(src, 'after-kill')
            if rc2 == 1 and (('TooBig' in err2 and 'nothing was written' in err2) or ('GroupOrOption' in err2 and 'file was not touched' in err2)):
                assert sha(src) == pre2, ('guard refusal changed the source', f)
                res.append({'frac': f, 'phase': ph, 'state': st, 'next_save': 'refused_toobig'}); print(' ', json.dumps(res[-1])); continue
            assert rc2 == 0 and 'PH saved' in out2, ('SAVE! after the kill failed', f, rc2, err2[-500:])
            assert g(rvt_params.params(src).get(E)).get('Comments') == 'after-kill'
            side2 = [x for x in os.listdir(d) if x != 's.rte']
            res.append({'frac': f, 'phase': ph, 'state': st, 'srcdir_left': side, 'srcdir_after_next_save': side2, 'tmpdir_new': len(tmp_new)})
            print(' ', json.dumps(res[-1]))
        stale = len(os.listdir(TMP)) - len(base_left)
        print(Y, 'PASS %d kills: no mixed file, next SAVE! ok; TMPDIR entries left by killed runs: %d' % (len(res), stale))
        return res
    finally: shutil.rmtree(T, ignore_errors=True)


if __name__ == '__main__': test_kill_edit_phase()
