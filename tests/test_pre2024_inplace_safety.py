"""In-place SAVE! (overwrite) safety on Revit 2020-2023 through the per-op year gate (RVTBALLET_PRE2024_OPS=1, set_string Comments), one public Autodesk sample
per year (the same element whose SAVE AS output passed the Revit VM full judge). Per year:
  normal   : overwrite succeeds, a backup of the original exists, savegate.restore brings back the byte-identical original;
  kill     : SIGKILL at savegate atomic steps tmp_written / before_replace / after_replace -> the file is the original or a complete file (no source damage);
  enospc   : volume full (rootless tmpfs, 0 and 1024 KB left) -> refused, original byte-identical, no leftovers;
  gate off : without RVTBALLET_PRE2024_OPS, and with the shipped savegate oracle gate (pre-2024 overwrite closed), the overwrite is refused, file untouched.
The safety modes use a test-only gate.json opening that year (the mechanics under test are savegate backup/atomic replace on these years).
Fails without the per-op gate (normal mode refused) and without savegate's atomic replace (kill/enospc). Needs ~/rvt-research/corpus; YEARS=2021,2022 limits.
KEEP_OUT=dir copies each normal-mode overwritten file there (for the Revit VM judge)."""
import os, sys, glob, json, shutil, signal, hashlib, tempfile, subprocess
HERE = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SG = os.path.expanduser('~/src/savegate'); C = os.path.expanduser('~/rvt-research/corpus')
CASES = {'2020': ('2020/18_rst_basic_sample_project.rvt', 493612), '2021': ('2021/62_Construction-DefaultMetric.rte', 281147),
         '2022': ('2022/65_Construction-DefaultMetric.rte', 281147), '2023': ('2023/68_Construction-DefaultMetric.rte', 281147)}
CHILD = r'''
import os, sys, hashlib, shutil, signal, json
sys.path[:0] = [%(here)r, %(sg)r]
d, src0, eid, mode = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
os.environ.update(SAVEGATE_JOURNAL=d + '/.j', SAVEGATE_CACHE=d + '/.c', RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ALLOW_OVERWRITE='1')
from rvtballet import save, edit
from savegate import atomic
import savegate as sg
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
src = os.path.join(d, 'p' + os.path.splitext(src0)[1]); shutil.copy(src0, src); h0 = sha(src); print('H0', h0, flush=True)
if mode.startswith('kill:'):
    at = mode[5:]; atomic._hook = lambda n: os.kill(os.getpid(), signal.SIGKILL) if n == at else None
try:
    ss = save.SaveSessions(); ss.doc('m', src)
    save.add_edit(ss, 'm', src, edit.validate_op({'op': 'set_string', 'eid': eid, 'param': 'Comments', 'value': 'inplace-safety'}))
    if mode.startswith('enospc:'):
        with open(os.path.join(d, 'filler'), 'wb') as f:
            try:
                while True: f.write(b'\0' * 65536); f.flush()
            except OSError: pass
        fp = os.path.join(d, 'filler'); os.truncate(fp, max(0, os.path.getsize(fp) - int(mode[7:]) * 1024))
    save.save_overwrite(ss, 'm', src); print('SAVE ok', flush=True)
except Exception as e: print('SAVE ERR', type(e).__name__, str(e)[:160].replace('\n', ' '), flush=True)
h = sha(src); from savegate.adapters import RvtAdapter
print('STATE', 'original' if h == h0 else 'new', 'damage', bool(RvtAdapter().source_damage(open(src, 'rb').read())), flush=True)
print('LEFT', json.dumps(sorted(f for f in os.listdir(d) if not f.startswith('.') and f not in (os.path.basename(src), 'filler'))), flush=True)
if mode == 'normal' and h != h0:
    if os.environ.get('KEEP_OUT'): shutil.copy(src, os.path.join(os.environ['KEEP_OUT'], 'ip_%%s%%s' %% (os.environ['Y'], os.path.splitext(src)[1])))
    bl = sg.list_backups(src); print('BACKUPS', len(bl), flush=True)
    sg.restore(src, 0); print('RESTORED', 'identical' if sha(src) == h0 else 'DIFFERENT', flush=True)
'''

def run(y, rel, eid, mode, gate=True, tmpfs_mb=None, oracle=True):
    T = tempfile.mkdtemp(); env = dict(os.environ, Y=y, TMPDIR=T)
    env.pop('RVTBALLET_PRE2024_OPS', None); env.pop('SAVEGATE_GATE', None)
    if oracle: json.dump({'rvt': {y: 'open'}}, open(T + '/gate.json', 'w')); env['SAVEGATE_GATE'] = T + '/gate.json'      # test-only: the shipped oracle gate keeps pre-2024 overwrite closed (asserted below)
    if gate: env['RVTBALLET_PRE2024_OPS'] = '1'
    try:
        open(T + '/c.py', 'w').write(CHILD % {'here': HERE, 'sg': SG}); d = T + '/w'; os.makedirs(d)
        args = [sys.executable, T + '/c.py', d, os.path.join(C, rel), str(eid), mode]
        if tmpfs_mb: args = ['unshare', '-rm', 'sh', '-c', 'mount -t tmpfs -o size=%dm tmpfs %s && exec "$@"' % (tmpfs_mb, d), 'sh'] + args
        p = subprocess.run(args, capture_output=True, text=True, timeout=3600, env=env); o = p.stdout
        if mode.startswith('kill:'):      # the child died: judge the file from outside (original, or complete = no savegate source damage)
            fs = [f for f in glob.glob(d + '/p.*')]; h0 = next((l.split()[1] for l in o.splitlines() if l.startswith('H0')), None)
            if len(fs) != 1 or not h0: o += '\nKILLSTATE missing'
            else:
                b = open(fs[0], 'rb').read()
                if hashlib.sha256(b).hexdigest() == h0: o += '\nKILLSTATE original'
                else:
                    sys.path.insert(0, SG); from savegate.adapters import RvtAdapter
                    o += '\nKILLSTATE ' + ('complete' if not RvtAdapter().source_damage(b) else 'DAMAGED')
            o += '\nKILLLEFT ' + json.dumps(sorted(f for f in os.listdir(d) if not f.startswith('.') and not f.startswith('p.')))
        return p.returncode, o, p.stderr[-600:]
    finally: shutil.rmtree(T, ignore_errors=True)

def main():
    ys = [y for y in (os.environ.get('YEARS') or ','.join(CASES)).split(',') if os.path.exists(os.path.join(C, CASES[y][0]))]
    if not ys: print('skipped (corpus absent)'); return
    if os.environ.get('KEEP_OUT'): os.makedirs(os.environ['KEEP_OUT'], exist_ok=True)
    bad = []; log = []
    for y in ys:
        rel, eid = CASES[y]
        rc, o, e = run(y, rel, eid, 'normal', gate=False); log.append((y, 'gate-off', o.split('SAVE ')[1][:60] if 'SAVE ' in o else e[-120:]))
        if 'SAVE ERR' not in o or 'STATE original damage False' not in o: bad.append((y, 'gate-off not refused/untouched', o, e))
        rc, o, e = run(y, rel, eid, 'normal', oracle=False); log.append((y, 'shipped oracle gate', [l for l in o.splitlines() if l[:4] in ('SAVE', 'STAT')]))
        if 'SAVE ERR GateClosed' not in o or 'STATE original damage False' not in o: bad.append((y, 'shipped gate did not refuse overwrite', o, e))
        rc, o, e = run(y, rel, eid, 'normal'); log.append((y, 'normal', [l for l in o.splitlines() if l[:4] in ('SAVE', 'STAT', 'BACK', 'REST')]))
        if not ('SAVE ok' in o and 'STATE new damage False' in o and 'RESTORED identical' in o and 'LEFT []' in o) or 'BACKUPS 0' in o: bad.append((y, 'normal', o, e))
        for at in ('tmp_written', 'before_replace', 'after_replace'):
            rc, o, e = run(y, rel, eid, 'kill:' + at); ks = [l for l in o.splitlines() if l.startswith('KILL')]
            log.append((y, 'kill ' + at, ks))
            if rc != -signal.SIGKILL: bad.append((y, 'kill ' + at + ' hook never fired rc=%s' % rc, o, e)); continue
            if not any(l in ('KILLSTATE original', 'KILLSTATE complete') for l in ks): bad.append((y, 'kill ' + at, o, e))
        sz = os.path.getsize(os.path.join(C, rel)) // 1048576 * 2 + 8
        for kb in (0, 1024):
            rc, o, e = run(y, rel, eid, 'enospc:%d' % kb, tmpfs_mb=sz)
            if 'STATE' not in o and 'unshare' in e: log.append((y, 'enospc', 'skipped (no unshare)')); break
            log.append((y, 'enospc %d' % kb, [l for l in o.splitlines() if l[:4] in ('SAVE', 'STAT', 'LEFT')]))
            if not ('SAVE ERR' in o and 'STATE original damage False' in o and 'LEFT []' in o): bad.append((y, 'enospc %d' % kb, o, e))
    for l in log: print('OUTCOME', l)
    assert not bad, bad
    print('OK', ys)

if __name__ == '__main__': main()
