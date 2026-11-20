"""In-place save when the opened path is a FILE symlink (link -> real file): the safe outcomes are (a) refused with the real file byte-identical and the link intact, or (b) the real file edited atomically and the link kept. Never: link replaced by a regular file while the real file stays stale and unreported, a dangling link, or a half-written file. Synthetic cols2 .rte (skips without it). python tests/test_inplace_filelink.py"""
import os, sys, shutil, hashlib, subprocess, tempfile
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
S = os.path.expanduser('~/c2x-cols2.rte')
if not os.path.exists(S): print('skip'); sys.exit(0)
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
T = tempfile.mkdtemp(); fails = []
try:
    h0 = sha(S); os.makedirs(T + '/real'); shutil.copy(S, T + '/real/f.rte'); os.symlink('real/f.rte', T + '/lnk.rte')
    open(T + '/g.json', 'w').write('{"rvt": {"2024": "open"}}')
    env = dict(os.environ, SAVEGATE_GATE=T + '/g.json', SAVEGATE_JOURNAL=T + '/j', SAVEGATE_CACHE=T + '/c', RVTBALLET_ALLOW_OVERWRITE='1')
    r = subprocess.run([os.path.join(HERE, 'bin', 'rvt-ballet'), 'edit', T + '/lnk.rte', '--in-place', '--move', '301592', '1', '0', '0'], capture_output=True, text=True, env=env, timeout=900)
    islink = os.path.islink(T + '/lnk.rte'); real = sha(T + '/real/f.rte'); resolved = os.path.exists(T + '/lnk.rte')
    print('rc', r.returncode, 'link kept', islink, 'real changed', real != h0, 'link resolves', resolved, '|', (r.stdout + r.stderr).strip()[-160:].replace('\n', ' '))
    if not resolved: fails.append('dangling link')
    if r.returncode == 0:
        if not islink: fails.append('success but link replaced by a regular file (real file stale: %s)' % (real == h0))
        elif real == h0: fails.append('success reported, link kept, real file unchanged')
    else:
        if real != h0: fails.append('refused but real file changed')
        if not islink: fails.append('refused but link replaced')
    print('stray', sorted(x for x in os.listdir(T) if x not in ('real', 'lnk.rte', 'g.json', 'j', 'c')), sorted(os.listdir(T + '/real')))
finally: shutil.rmtree(T, ignore_errors=True)
assert not fails, fails
print('file-symlink in-place save safe')
