"""in-place edit when a stale *.sgtmp from a killed earlier save sits next to the target: save must succeed (or refuse cleanly), target never damaged, the stale file is never promoted to the target. python tests/test_inplace_stale_sgtmp.py"""
import os, sys, shutil, hashlib, subprocess, tempfile, glob
S = os.path.expanduser('~/rvtfix/corpus/2024/42_Snowdon_Towers_Sample_HVAC.rvt')
if not os.path.exists(S): print('sample absent: skipped'); sys.exit(0)
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
D = tempfile.mkdtemp()
try:
    P = D + '/ip.rvt'; shutil.copy(S, P); h0 = sha(P)
    stale = []
    for n in ('.ip.rvt.abc123.sgtmp', 'ip.rvt.sgtmp', '.ip.rvt.zzz.sgtmp'):
        open(D + '/' + n, 'wb').write(b'GARBAGE-PARTIAL' * 100); stale.append(n)
    open(D + '/gate.json', 'w').write('{"rvt": {"2024": "open"}}')
    env = dict(os.environ, SAVEGATE_JOURNAL=D + '/j', SAVEGATE_CACHE=D + '/c', RVTBALLET_ALLOW_OVERWRITE='1', SAVEGATE_GATE=D + '/gate.json')
    r = subprocess.run([os.path.join(HERE, 'bin', 'rvt-ballet'), 'edit', P, '--in-place', '--set-string', '1365188', 'Mark', 'x'], capture_output=True, text=True, env=env, timeout=1800)
    hp = sha(P)
    garbage_promoted = open(P, 'rb').read(15) == b'GARBAGE-PARTIAL'
    print('rc', r.returncode, 'dest changed', hp != h0, 'garbage promoted', garbage_promoted, (r.stdout + r.stderr)[-200:].replace('\n', ' '))
    assert not garbage_promoted, 'stale tmp promoted to target'
    assert r.returncode == 0 or hp == h0, 'refused but dest changed'
    print('stale sgtmp in-place ok')
finally: shutil.rmtree(D, ignore_errors=True)
