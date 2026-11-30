"""c4x-opusyears 240 (copy of 220 for the FAMILY rename): SIGKILL an in-place SAVE! of a family rename (opt-in RVTBALLET_ENABLE_FAMRENAME,
FamilyBase.m_name + FamilySurrogate co-rename, product save_as VM PASS j238) at each savegate atomic
step (tmp_written, before_replace, after_replace), then (235) re-save the killed file normally: no orphan temp/lock left. Afterwards the model file must be EITHER byte-identical to the original OR byte-identical
to the complete saved output (which the Revit VM judged), never anything else. Private copy + private gate (the production gate keeps 2025
overwrite closed). The uninterrupted SAVE! bytes must also equal a SAVE AS of the same edit. Autodesk 2025 Construction template,
family 299184 / surrogate 299518; skips if absent."""
import os, sys, hashlib, signal, subprocess, tempfile, shutil
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.expanduser('~/rvt-research/corpus/2025/74_Construction-DefaultMetric.rte')
V = 'c240 kill famrename'
CHILD = r'''
import os, sys, signal
sys.path[:0] = [%(h)r, os.path.expanduser('~/src/savegate'), os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
from savegate import atomic
at = os.environ.get('KILL_AT')
if at: atomic._hook = lambda name: os.kill(os.getpid(), signal.SIGKILL) if name == at else None
from rvtballet import save, edit
F = sys.argv[1]; ss = save.SaveSessions()
try:
    save.add_edit(ss, 'm', F, edit.validate_op({'op': 'set_string', 'eid': 299184, 'field': 'FamilyBase.m_name', 'value': %(v)r}))
    if len(sys.argv) > 2: save.save_as(ss, 'm', F, sys.argv[2]); print('SAVED')
    else: save.save_overwrite(ss, 'm', F); print('SAVED')
finally: [x.close() for x in ss.docs.values()]
''' % {'h': H, 'v': V}
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
if not os.path.exists(SRC): print('skip: sample absent'); sys.exit(0)
T = tempfile.mkdtemp(prefix='c240-'); bad = []
try:
    child = T + '/child.py'; open(child, 'w').write(CHILD)
    open(T + '/gate.json', 'w').write('{"rvt": {"2025": "open"}}')
    def run(at, sub, fresh=True, extra=()):
        d = T + '/' + sub; F = d + '/m.rte'
        if fresh: os.makedirs(d); shutil.copy(SRC, F)
        env = dict(os.environ, SAVEGATE_GATE=T + '/gate.json', SAVEGATE_JOURNAL=d + '/j', SAVEGATE_CACHE=d + '/c', RVTBALLET_ALLOW_OVERWRITE='1', RVTBALLET_ENABLE_FAMRENAME='1',
                   RVTBALLET_EDIT_BACKEND='rvtedit', RVT_GEOM='1', RVTPLAT_MEM_GB='3', RVT_CORE_NOCACHE='1', TMPDIR=d)
        env.pop('KILL_AT', None)
        if at: env['KILL_AT'] = at
        p = subprocess.run([sys.executable, child, F, *extra], env=env, capture_output=True, text=True, timeout=1800)
        return p.returncode, F, p.stdout[-200:] + p.stderr[-300:]
    h0 = sha(SRC)
    rc, F, out = run(None, 'ref')
    if rc != 0 or 'SAVED' not in out: print('FAIL reference save |', out); sys.exit(1)
    h1 = sha(F); print('reference save ok', h0[:12], '->', h1[:12])
    rc, Fa, out = run(None, 'saveas', extra=(T + '/as.rte',))
    if rc != 0 or 'SAVED' not in out: print('FAIL save_as |', out); sys.exit(1)
    print('SAVE AS bytes == SAVE! bytes', sha(T + '/as.rte') == h1, '| SAVE AS left source untouched', sha(Fa) == h0)
    if sha(T + '/as.rte') != h1 or sha(Fa) != h0: bad.append(('saveas', sha(T + '/as.rte')[:12], h1[:12]))
    for at in ('tmp_written', 'before_replace', 'after_replace'):
        rc, F, out = run(at, at)
        h = sha(F) if os.path.exists(F) else 'MISSING'
        state = 'original' if h == h0 else 'complete' if h == h1 else 'BAD'
        killed = rc == -signal.SIGKILL
        print(at, 'rc', rc, 'killed', killed, 'file', state)
        if not killed or state == 'BAD': bad.append((at, rc, state))
        debris = [x for x in os.listdir(os.path.dirname(F)) if x not in ('m.rte', 'j', 'c')]
        if debris: print('   files beside the model:', debris[:5])
        if state == 'original':      # 235: the next SAVE! of the same file must take over the stale lock, sweep the orphan temp copy and save normally
            rc2, F2, out2 = run(None, at, fresh=False)
            left = [x for x in os.listdir(os.path.dirname(F)) if x.endswith('.sgtmp') or x.endswith('.savegate-lock')]
            ok2 = rc2 == 0 and 'SAVED' in out2 and sha(F) == h1 and not left
            print('   re-save after kill: rc', rc2, 'equals reference', sha(F) == h1, 'temp/lock left', left)
            if not ok2: bad.append((at, 'resave', rc2, left, out2[-150:]))
finally:
    shutil.rmtree(T, ignore_errors=True)
assert not bad, bad
print('ok')
