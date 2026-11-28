"""rvt_dup_owner_type, Revit 2025, FAMILY-LESS owner type (Element.m_famId = -1), positive path (c3x-opusdiag 2026-11-28, queue 41).
The 2025 mode with a Family edit is suspended (VM cases74 escape); a family-less type edits no existing element (Revit's own twin: no
change beyond session churn) and is VM PASS on 2025 Electrical/HVAC/Plumbing (cases76/78, product cases79). Before this change every 2025
run was refused. Now: exit 0, 'family none', output written, seed unchanged, no temp files. Slow (one model build): RVT_SLOW=1.
Autodesk 2025 Electrical sample; skipped when absent."""
import glob, hashlib, os, subprocess, sys, tempfile, pytest
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); T = os.path.join(H, 'tools', 'rvt_dup_owner_type.py')
S25 = sorted(glob.glob(os.path.expanduser('~/rvt-research/corpus/2025/*Electrical.rvt')))
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
@pytest.mark.skipif(not S25 or not os.environ.get('RVT_SLOW'), reason='sample absent or RVT_SLOW unset')
def test_2025_familyless_text_type_duplicate():
    d = tempfile.mkdtemp(); o = os.path.join(d, 'out.rvt'); before = sha(S25[0])
    e = dict(os.environ, RVTBALLET_DUP_OWNER_TYPE='1', RVT_CORE_NOCACHE='1'); e.pop('RVTBALLET_DUP_OWNER_TYPE_2025_UNSAFE', None)
    r = subprocess.run([sys.executable, T, S25[0], o, '10352', 'WL nf test'], capture_output=True, text=True, env=e)
    assert r.returncode == 0 and r.stdout.startswith('ok ') and 'family none' in r.stdout, r.stdout + r.stderr
    assert os.path.getsize(o) > 0 and sha(S25[0]) == before and os.listdir(d) == ['out.rvt']
