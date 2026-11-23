"""in-place edit of a copy of an Autodesk sample with ONE flipped byte (offsets spread over the file, found to be carried through by the raw library path)
must be refused (rc 3) with the file byte-identical and no backup. Uses ~/rvt-research/corpus/2024/71_Construction-DefaultMetric.rte (skipped when absent),
a private copy and a TEMP gate file. OFFS=n limits the count. python tests/test_inplace_flip_sweep.py"""
import os, sys, shutil, hashlib, subprocess, tempfile
S = os.path.expanduser(os.environ.get('SAMPLE', '~/rvt-research/corpus/2024/71_Construction-DefaultMetric.rte'))
YEAR = os.environ.get('YEAR', '2024'); EID = os.environ.get('EID', '281147')
if not os.path.exists(S): print('sample absent: skipped'); sys.exit(0)
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
OFFS = [595458, 621827, 889260, 1192298, 1344456, 1787297, 1847214, 2027342, 2351409, 2535860, 2544961, 2757098, 3074850,
        3174714, 3247643, 3336974, 3776073, 3842841, 3953304, 4278345, 4681557, 4970705, 5007982, 5270762]
if os.environ.get('OFFLIST'): OFFS = [int(x) for x in os.environ['OFFLIST'].split(',')]    # explicit offsets, e.g. OLE header/FAT/directory region
elif 'SAMPLE' in os.environ:    # other sample: N offsets spread over the file (never the first/last 1%)
    n = int(os.environ.get('OFFS', 8)); sz = os.path.getsize(S); OFFS = [int(sz * (0.02 + 0.96 * (i + .5) / n)) for i in range(n)]
else: OFFS = OFFS[:int(os.environ.get('OFFS', len(OFFS)))]
T = tempfile.mkdtemp(); fails = []; ctl = None
try:
    for off in [None] + OFFS:      # None = pristine control: the same edit on an undamaged copy MUST succeed (else a refusal below proves nothing)
        D = os.path.join(T, str(off)); os.makedirs(D); P = D + '/ip' + os.path.splitext(S)[1]; shutil.copy(S, P)
        if off is not None:
            with open(P, 'r+b') as f:
                f.seek(off); c = f.read(1); f.seek(off); f.write(bytes([c[0] ^ 0x55]))
        before = sha(P); open(D + '/gate.json', 'w').write('{"rvt": {"%s": "open"}}' % YEAR)
        env = dict(os.environ, SAVEGATE_JOURNAL=D + '/j', SAVEGATE_CACHE=D + '/c', RVTBALLET_ALLOW_OVERWRITE='1', SAVEGATE_GATE=D + '/gate.json')
        r = subprocess.run([os.path.join(HERE, 'bin', 'rvt-ballet'), 'edit', P, '--in-place', '--set-string', EID, 'Comments', 'x'],
                           capture_output=True, text=True, env=env, timeout=int(os.environ.get('TMO', 900)))
        bk = [f for dp, _, fs in os.walk(D) for f in fs if '.savegate' in dp]
        if off is None: ctl = sha(P) if r.returncode == 0 else None
        # a flip in zero slack (file tail) is normalised by the save: accepted only if the output equals the pristine control output byte for byte
        ok = (r.returncode == 0 and sha(P) != before) if off is None else ((r.returncode != 0 and sha(P) == before and not bk) or (r.returncode == 0 and sha(P) == ctl))
        print(off, 'rc', r.returncode, 'unchanged', sha(P) == before, 'backups', len(bk), 'OK' if ok else 'FAIL', flush=True)
        if not ok: fails.append(off)
        shutil.rmtree(D, ignore_errors=True)
finally: shutil.rmtree(T, ignore_errors=True)
assert not fails, 'flipped-byte source written or not left intact at offsets %s' % fails
print('in-place flip sweep ok (control + %d offsets)' % len(OFFS))
