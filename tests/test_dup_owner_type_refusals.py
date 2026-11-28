"""rvt_dup_owner_type (c3x-opusdiag 2026-11-28): fails closed. Off by default, refuses unsupported years / 2026 multi-partition files, refuses an existing output,
writes nothing in each case. Cheap: no model build (refusals come before any decode). Autodesk samples; skipped when absent."""
import glob, os, subprocess, sys, tempfile, pytest
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); T = os.path.join(H, 'tools', 'rvt_dup_owner_type.py')
S25 = sorted(glob.glob(os.path.expanduser('~/rvt-research/corpus/2025/*Electrical.rvt'))); S26 = sorted(glob.glob(os.path.expanduser('~/rvt-research/corpus/2026/*Electrical.rvt')))
def run(seed, out, env=None, eid='729643', name='X dim'):
    e = dict(os.environ); e.pop('RVTBALLET_DUP_OWNER_TYPE', None); e.update(env or {})
    return subprocess.run([sys.executable, T, seed, out, eid, name], capture_output=True, text=True, env=e)
@pytest.mark.skipif(not S25, reason='sample absent')
def test_off_by_default():
    o = tempfile.mktemp(suffix='.rvt'); r = run(S25[0], o)
    assert r.returncode and 'RVTBALLET_DUP_OWNER_TYPE' in r.stderr and not os.path.exists(o)
@pytest.mark.skipif(not S26, reason='sample absent')
def test_2026_multipartition_refused():
    # the 2026 Electrical sample has several element partitions: Revit 2026 moves the newest one on this save (twin), not modelled
    o = tempfile.mktemp(suffix='.rvt'); r = run(S26[0], o, {'RVTBALLET_DUP_OWNER_TYPE': '1'})
    assert r.returncode and 'Revit moves the newest partition' in r.stderr and not os.path.exists(o)
@pytest.mark.skipif(not S25, reason='sample absent')
def test_existing_output_refused():
    fd, o = tempfile.mkstemp(suffix='.rvt'); os.write(fd, b'keep'); os.close(fd)
    r = run(S25[0], o, {'RVTBALLET_DUP_OWNER_TYPE': '1'})
    assert r.returncode and 'already exists' in r.stderr and open(o, 'rb').read() == b'keep'
H48 = sorted(glob.glob(os.path.expanduser('~/rvt-research/corpus/2025/48_*HVAC.rvt')))
@pytest.mark.skipif(not H48 or os.environ.get('RVT_SLOW') != '1', reason='slow (RVT_SLOW=1) or sample absent')
def test_2025_with_family_builds_members():
    """VM cases74 escape sample (2025 HVAC, text type 96035, Family 96031): the with-Family mode was suspended; it now copies the Family's
    21 m_famId members (VM cases86/88 PASS) and the build passes every gate, vcheck family_members_missing included"""
    d = tempfile.mkdtemp(); o = os.path.join(d, 'o.rvt')
    e = dict(os.environ); e['RVTBALLET_DUP_OWNER_TYPE'] = '1'
    r = subprocess.run([sys.executable, T, H48[0], o, '96035', 'X t'], capture_output=True, text=True, env=e)
    assert r.returncode == 0 and r.stdout.startswith('ok') and 'family 96031' in r.stdout and os.path.exists(o), r.stdout + r.stderr
@pytest.mark.skipif(not S25, reason='sample absent')
def test_existing_type_name_refused():
    """c3x-opusdiag 11-28: duplicating onto a name a type of the same class already has (here the source's own name '3/32"') must refuse,
    nothing written (Revit's Duplicate refuses existing names; the tool only checked characters)"""
    d = tempfile.mkdtemp(); o = os.path.join(d, 'o.rvt')
    r = run(S25[0], o, {'RVTBALLET_DUP_OWNER_TYPE': '1'}, eid='96035', name='3/32"')
    assert r.returncode and 'already exists' in r.stderr and not os.path.exists(o), r.stdout + r.stderr
@pytest.mark.skipif(not S25 or os.environ.get('RVT_SLOW') != '1', reason='slow (RVT_SLOW=1) or sample absent')
def test_sigterm_cleans_build_dir():
    """c3x-opusdiag 11-28: SIGTERM during the build (timeout, service stop) must leave neither the output nor the dupown_* temp dir"""
    import time, signal
    d = tempfile.mkdtemp(); o = os.path.join(d, 'o.rvt'); e = dict(os.environ); e['RVTBALLET_DUP_OWNER_TYPE'] = '1'
    p = subprocess.Popen([sys.executable, T, S25[0], o, '96035', 'X sig'], env=e, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    t0 = time.time()
    while not glob.glob(os.path.join(d, 'dupown_*')) and p.poll() is None and time.time() - t0 < 900: time.sleep(0.5)
    assert p.poll() is None, 'tool ended before building: ' + p.stderr.read()
    time.sleep(3); p.send_signal(signal.SIGTERM); err = p.communicate(timeout=300)[1]
    assert p.returncode and not os.path.exists(o) and not glob.glob(os.path.join(d, 'dupown_*')), (os.listdir(d), err[-300:])
