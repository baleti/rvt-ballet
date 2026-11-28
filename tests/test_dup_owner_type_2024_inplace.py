"""rvt_dup_owner_type, Revit 2024 single-partition IN-PLACE mode, positive path (c3x-opusdiag 2026-11-28).
The 2024 layout patches the Family absorbed-set record in its only copy (VM cases69b tc24n PASS). Before the fix the tool ran
vcheck --seed without declaring that Family as edited, so the gate refused every 2024 run ('seed records altered/reordered').
Now: exit 0, output written, the new type reads back, and the seed is unchanged. Slow (one model build, ~3 GB): RVT_SLOW=1.
Autodesk 2024 HVAC sample; skipped when absent."""
import glob, hashlib, os, subprocess, sys, tempfile, pytest
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); T = os.path.join(H, 'tools', 'rvt_dup_owner_type.py')
S24 = sorted(glob.glob(os.path.expanduser('~/rvt-research/corpus/2024/*HVAC.rvt')))
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
@pytest.mark.skipif(not S24 or not os.environ.get('RVT_SLOW'), reason='sample absent or RVT_SLOW unset')
def test_2024_text_type_duplicate_in_place():
    d = tempfile.mkdtemp(); o = os.path.join(d, 'out.rvt'); before = sha(S24[0])
    e = dict(os.environ, RVTBALLET_DUP_OWNER_TYPE='1', RVT_CORE_NOCACHE='1')
    r = subprocess.run([sys.executable, T, S24[0], o, '105617', 'WL t24 test'], capture_output=True, text=True, env=e)
    assert r.returncode == 0 and r.stdout.startswith('ok '), r.stdout + r.stderr
    assert os.path.getsize(o) > 0 and sha(S24[0]) == before
    assert os.listdir(d) == ['out.rvt']      # temp build dir removed, nothing else left beside the output
