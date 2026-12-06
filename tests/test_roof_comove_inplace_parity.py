"""# RVT_TEST_TIMEOUT=3600. c7x-opusmoves queue 161: in-place SAVE! of the default roof co-move (2024-2026, q151). The generic SAVE!
dependents rule refused any moved element that 'hosts 1 element(s)' (q153); save._roof_comove_exempt lets exactly the edit-layer co-move
shape through. Checks, on a COPY with a private gate/journal/cache (the live gate is never touched):
  - with the exemption: the in-place output is byte-identical to the SAVE AS output that passed judge1 in the Revit VM (q151), the backup
    equals the original;
  - with the exemption stubbed out (pre-fix behaviour): refused, the copy unchanged.
Local Revit-made bases only (glazing roof + 1 hosted panel on an Autodesk 2025 template); skips when absent. Measured 3/3 years 12-06."""
import os, sys, glob, json, shutil, hashlib, subprocess, tempfile
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
BASE = os.path.expanduser('~/c2x-diff/c2rfh25/after.rte'); VMPASS = os.path.expanduser('~/c3x-opusmoves-work/q151/mv_c2rfh25.rte'); ROOF = '759531'
if not (os.path.isfile(BASE) and os.path.isfile(VMPASS)): print('skip'); sys.exit(0)
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
CODE = ("import sys, os\nsys.path.insert(0, %r)\nfrom rvtballet import save\n"
        "if os.environ.get('Q161_NO_EXEMPT') == '1': save._roof_comove_exempt = lambda mem, ops, d: mem\n"
        "from rvtballet.cli import main; main()" % os.path.abspath(R))


def inplace(no_exempt):
    T = tempfile.mkdtemp(prefix='q161-')
    try:
        f = os.path.join(T, 'm.rte'); shutil.copyfile(BASE, f); h0 = sha(f)
        json.dump({'rvt': {'2024': 'open', '2025': 'open', '2026': 'open'}}, open(os.path.join(T, 'gate.json'), 'w'))
        env = dict(os.environ, RVTBALLET_ALLOW_OVERWRITE='1', SAVEGATE_GATE=os.path.join(T, 'gate.json'), SAVEGATE_JOURNAL=os.path.join(T, 'j'),
                   SAVEGATE_CACHE=os.path.join(T, 'c'), RVT_CORE_NOCACHE='1', RVTPLAT_MEM_GB=os.environ.get('RVTPLAT_MEM_GB', '3.6'),
                   Q161_NO_EXEMPT='1' if no_exempt else '0')
        env.pop('RVTBALLET_ROOF_COMOVE', None)
        r = subprocess.run([sys.executable, '-c', CODE, 'edit', f, '--move', ROOF, '1', '0', '0', '--in-place'], cwd=T, env=env,
                           capture_output=True, text=True, stdin=subprocess.DEVNULL)
        bk = glob.glob(os.path.join(T, '.savegate', 'm.rte.*'))
        return r.returncode, h0, sha(f), [sha(b) for b in bk], (r.stdout + r.stderr)[-400:]
    finally: shutil.rmtree(T, ignore_errors=True)


rc, h0, h1, bks, log = inplace(no_exempt=False)
assert rc == 0, ('in-place co-move refused', log)
assert h1 == sha(VMPASS), ('in-place output differs from the VM-PASS SAVE AS bytes', log)
assert h0 in bks, ('no backup equal to the original', bks)
print('in-place == VM-PASS bytes, backup == original')
rc, h0, h1, bks, log = inplace(no_exempt=True)
assert rc != 0 and h1 == h0 and 'refused' in log.lower(), ('without the exemption the in-place save must be refused, file unchanged', rc, log)
print('without exemption: refused, file unchanged'); print('pass')
