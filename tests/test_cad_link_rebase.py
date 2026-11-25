"""c6x-opusfams 2026-11-25: tools/famload/cad_link_rebase.py (Link CAD transplant = fam_rebase + TransmissionData entry) must reproduce the
Revit-VM-PASS builds byte for byte: Autodesk HVAC 2025 vendor original (VM judge1 PASS cad25t2) and rst_basic 2023 vendor original (judge1 PASS,
hashes identical to Revit's own witness). Inputs are local Revit-made witnesses on Autodesk samples + a synthetic DWG; skipped when absent."""
import os, sys, subprocess, tempfile, hashlib
H = os.path.dirname(os.path.abspath(__file__)); TOOL = os.path.join(H, '..', 'tools', 'famload', 'cad_link_rebase.py'); X = os.path.expanduser
CASES = [('~/c2x-diff/of_cad25', '~/c3x-tmp-port5/hvac2025.rvt', '5171b0981df7ecb2'), ('~/c2x-diff/of_cad2023', '~/scratch-c6xof/mv/rst2023.rvt', 'c48b328f4a51dd09')]
n = 0
for w, tgt, sha in CASES:
    w, tgt = X(w), X(tgt)
    if not (os.path.exists(w + '/after.rvt') and os.path.exists(tgt)): print('skip', w); continue
    out = os.path.join(tempfile.mkdtemp(), 'o.rvt')
    r = subprocess.run([sys.executable, TOOL, w + '/base.rvt', w + '/after.rvt', tgt, out], capture_output=True, text=True, timeout=3000)
    assert r.returncode == 0, r.stderr[-400:]
    got = hashlib.sha256(open(out, 'rb').read()).hexdigest()
    assert got.startswith(sha), 'output %s differs from the VM-PASS build %s' % (got[:16], sha); n += 1; print('ok', os.path.basename(w))
print('cad_link_rebase OK', n)
