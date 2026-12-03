"""In-place edit started with stdout (or stdout AND stderr) CLOSED as file descriptors (`>&-`, a daemon without std streams): sys.stdout is
None. Before the fix the save completed but the final flush raised AttributeError -> rc 1 and a traceback, so a calling script saw a failure
for a written file and a retry would apply the move twice. Now: rc 0, the file holds the edit, it reads back. Synthetic cols2 .rte (local)."""
import os, sys, shutil, hashlib, subprocess, tempfile
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
S = os.path.expanduser('~/c2x-cols2.rte')
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
if not os.path.exists(S): print('skip'); sys.exit(0)
T = tempfile.mkdtemp(); fails = []
try:
    for mode, redir in (('stdout_fd_closed', '>&-'), ('both_fd_closed', '>&- 2>&-')):
        D = os.path.join(T, mode); os.makedirs(D); P = D + '/ip.rte'; shutil.copy(S, P); h0 = sha(P)
        open(D + '/gate.json', 'w').write('{"rvt": {"2024": "open"}}')
        env = dict(os.environ, SAVEGATE_JOURNAL=D + '/j', SAVEGATE_CACHE=D + '/c', RVTBALLET_ALLOW_OVERWRITE='1', RVTBALLET_ROOMBOUND_WITH_ROOMS='1', SAVEGATE_GATE=D + '/gate.json')
        cmd = '"%s" edit "%s" --in-place --move 301592 1 0 0 %s' % (os.path.join(HERE, 'bin', 'rvt-ballet'), P, redir)
        r = subprocess.run(['sh', '-c', cmd], env=env, timeout=900)
        edited = sha(P) != h0
        r2 = subprocess.run([os.path.join(HERE, 'bin', 'rvt-ballet'), 'info', P], capture_output=True, text=True, env=env, timeout=300)
        print(mode, 'rc', r.returncode, 'edited' if edited else 'original', 'info rc', r2.returncode)
        if r.returncode != 0 or not edited or r2.returncode != 0: fails.append(mode)
finally: shutil.rmtree(T, ignore_errors=True)
assert not fails, 'closed-fd in-place save: wrong exit code or file state: %s' % fails
print('OK')
