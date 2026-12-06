"""c7x-opusmoves queue 186: two in-place SAVE!s in a row on the same file (floor move default ON 2024-2026): SAVE! with +1 ft, then
SAVE! with -1 ft on the result. On a COPY with a private gate/journal/cache (the live gate is never touched):
  - each in-place output is byte-identical to the SAVE AS output of the same edit on the same input (no in-place-only drift);
  - the backups hold the original and the intermediate state exactly;
  - nothing but the model and the .savegate folder is left in the folder (no stray temps);
  - prints whether the final bytes equal the original (queue 178 measures that rule separately).
Local Revit-made floor on an Autodesk 2024 template (c2fl24, kept local); skips when absent. RVT_TEST_TIMEOUT=5400."""
import os, sys, glob, json, shutil, hashlib, subprocess, tempfile
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
BASE = os.path.expanduser(os.environ.get('Q186_BASE', '~/c2x-diff/c2fl24/after.rte')); EID = os.environ.get('Q186_EID', '301555')
if not os.path.isfile(BASE): print('skip'); sys.exit(0)
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
T = tempfile.mkdtemp(prefix='q186-'); W = os.path.join(T, 'w'); os.makedirs(W)
json.dump({'rvt': {'2024': 'open', '2025': 'open', '2026': 'open'}}, open(os.path.join(T, 'gate.json'), 'w'))
env = dict(os.environ, RVTBALLET_ALLOW_OVERWRITE='1', SAVEGATE_GATE=os.path.join(T, 'gate.json'), SAVEGATE_JOURNAL=os.path.join(T, 'j'),
           SAVEGATE_CACHE=os.path.join(T, 'c'), RVT_CORE_NOCACHE='1', RVTPLAT_MEM_GB=os.environ.get('RVTPLAT_MEM_GB', '3.2'))
for k in ('RVTBALLET_MOVE_ANY', 'RVTBALLET_EDIT_BACKEND'): env.pop(k, None)


def cli(*args):
    r = subprocess.run([sys.executable, '-c', 'from rvtballet.cli import main; main()', 'edit'] + list(args), cwd=R, env=env,
                       capture_output=True, text=True, stdin=subprocess.DEVNULL)
    return r.returncode, (r.stdout + r.stderr)[-400:]


try:
    f = os.path.join(W, 'm.rte'); shutil.copyfile(BASE, f); h0 = sha(f); ext = os.path.join(T, 'saveas.rte')
    hs = [h0]
    for d in ('1', '-1'):
        src = os.path.join(T, 'in.rte'); shutil.copyfile(f, src); hin = sha(src)
        rc, log = cli(src, '--move', EID, d, '0', '0', '-o', ext); assert rc == 0 and os.path.isfile(ext), ('SAVE AS refused', d, log)
        hx = sha(ext); os.remove(ext); os.remove(src)
        rc, log = cli(f, '--move', EID, d, '0', '0', '--in-place'); assert rc == 0, ('SAVE! refused', d, log)
        h = sha(f); assert h != hin, ('SAVE! changed nothing', d)
        assert h == hx, ('in-place output differs from SAVE AS of the same edit', d)
        hs.append(h); print('SAVE!', d, '== SAVE AS bytes')
    bks = [sha(b) for b in glob.glob(os.path.join(W, '.savegate', 'm.rte.*'))]
    assert hs[0] in bks and hs[1] in bks, ('backups do not hold the original and the intermediate state', len(bks))
    extra = sorted(x for x in os.listdir(W) if x not in ('m.rte', '.savegate'))
    assert not extra, ('stray files left next to the model', extra)
    print('backups exact (%d), no stray files; final == original bytes: %s' % (len(bks), hs[2] == hs[0])); print('pass')
finally: shutil.rmtree(T, ignore_errors=True)
