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
    # the 2026 Electrical sample has several element partitions: the rename-up mode (lab VM cases94) needs its own opt-in until product outputs pass the VM
    o = tempfile.mktemp(suffix='.rvt'); r = run(S26[0], o, {'RVTBALLET_DUP_OWNER_TYPE': '1'})
    assert r.returncode and 'suspended' in r.stderr and not os.path.exists(o)
S26F = sorted(glob.glob(os.path.expanduser('~/rvt-research/corpus/2026/58_*Facades.rvt')))
@pytest.mark.skipif(not S26F, reason='sample absent')
def test_2026_multipartition_suspended_even_with_optin():
    # VM cases97 (c3x-opusdiag 11-29): with both opt-ins the Facades build passed every offline gate, Revit then reported 107 unusable families
    o = tempfile.mktemp(suffix='.rvt'); r = run(S26F[0], o, {'RVTBALLET_DUP_OWNER_TYPE': '1', 'RVTBALLET_DUP_OWNER_TYPE_2026MP': '1'}, eid='1391442', name='X fac')
    assert r.returncode and 'suspended' in r.stderr and not os.path.exists(o)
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

@pytest.mark.skipif(not H48 or os.environ.get('RVT_SLOW') != '1', reason='slow (RVT_SLOW=1) or sample absent')
def test_seed_changed_during_build_refused():
    """c3x-opusdiag 11-28: the seed is read by several build steps; if it changes meanwhile (here its mtime, as any save does) the build is
    refused and nothing is written (the output would mix two versions of the input)"""
    import shutil, time
    d = tempfile.mkdtemp(); seed = os.path.join(d, 's.rvt'); shutil.copyfile(H48[0], seed); o = os.path.join(d, 'o.rvt')
    e = dict(os.environ); e['RVTBALLET_DUP_OWNER_TYPE'] = '1'
    p = subprocess.Popen([sys.executable, T, seed, o, '96035', 'X seedchg'], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=e)
    for _ in range(600):
        if any(x.startswith('dupown_') for x in os.listdir(d)) or p.poll() is not None: break
        time.sleep(0.5)
    os.utime(seed, ns=(time.time_ns(), time.time_ns() + 10**9))
    out, err = p.communicate(timeout=7200)
    assert p.returncode and 'input file changed' in err and not os.path.exists(o), out + err
    assert not [x for x in os.listdir(d) if x.startswith('dupown_')]
@pytest.mark.skipif(not S25, reason='sample absent')
def test_design_options_refused():
    """c3x-opusdiag 11-29 (queue 87): no VM-proven sample has design options; a seed with DesignOption elements must refuse, nothing written.
    No Autodesk sample has one, so the count is faked through a pytest-only hook (the real count path is exercised by every other run)"""
    d = tempfile.mkdtemp(); o = os.path.join(d, 'o.rvt')
    r = run(S25[0], o, {'RVTBALLET_DUP_OWNER_TYPE': '1', 'RVTBALLET_DUP_OWNER_TYPE_FAKE_OPTIONS': '1'})
    assert r.returncode and 'design options' in r.stderr and not os.path.exists(o) and not os.listdir(d), r.stdout + r.stderr
@pytest.mark.skipif(not S25 or os.environ.get('RVT_SLOW') != '1', reason='slow (RVT_SLOW=1) or sample absent')
def test_write_failure_during_build_refuses_cleanly():
    """c3x-opusdiag 2026-11-29 queue 81: a write failure in the middle of the build (file-size limit 2 MB, as a full disk would do) must refuse,
    publish nothing, leave no dupown_* build dir and leave the seed byte-identical"""
    import hashlib, resource
    d = tempfile.mkdtemp(); o = os.path.join(d, 'o.rvt'); h0 = hashlib.sha256(open(S25[0], 'rb').read()).hexdigest()
    e = dict(os.environ); e['RVTBALLET_DUP_OWNER_TYPE'] = '1'
    lim = lambda: resource.setrlimit(resource.RLIMIT_FSIZE, (2 << 20, 2 << 20))
    r = subprocess.run([sys.executable, T, S25[0], o, '729643', 'X wfail'], capture_output=True, text=True, env=e, preexec_fn=lim)
    assert r.returncode and not os.path.exists(o), r.stdout + r.stderr
    assert not glob.glob(os.path.join(d, 'dupown_*')), os.listdir(d)
    assert hashlib.sha256(open(S25[0], 'rb').read()).hexdigest() == h0
def test_output_hardlink_of_seed_refused():
    """c3x-opusdiag 2026-11-29 queue 92: OUT = a hardlink of the seed (same inode, other name; realpath differs) must be refused before the
    seed is read, and the shared inode must keep its bytes (a publish onto it would rewrite the seed)"""
    d = tempfile.mkdtemp(); s = os.path.join(d, 's.rvt'); o = os.path.join(d, 'o.rvt')
    open(s, 'wb').write(b'seed bytes'); os.link(s, o)
    r = run(s, o, {'RVTBALLET_DUP_OWNER_TYPE': '1'})
    assert r.returncode and 'already exists' in r.stderr, r.stdout + r.stderr
    assert open(s, 'rb').read() == b'seed bytes' and os.stat(s).st_nlink == 2
A37 = os.path.expanduser('~/rvt-research/corpus/2023/37_rst_advanced_sample_project.rvt'); B38 = os.path.expanduser('~/rvt-research/corpus/2023/38_Arch_Link_Model.rvt')
@pytest.mark.skipif(not os.path.exists(A37), reason='sample absent')
def test_2023_needs_its_own_optin():
    """c3x-opusdiag 12-05: Revit 2023 takes the new-partition layout (lab e37b VM cases108/109 PASS); the in-place 2024 layout on 2023 failed in
    the VM (cases106 p37). The product 2023 mode stays behind RVTBALLET_DUP_OWNER_TYPE_2023=1 until product outputs pass the VM"""
    o = tempfile.mktemp(suffix='.rvt'); r = run(A37, o, {'RVTBALLET_DUP_OWNER_TYPE': '1', 'RVTBALLET_DUP_OWNER_TYPE_2023': ''}, eid='275350', name='X t23')
    assert r.returncode and 'RVTBALLET_DUP_OWNER_TYPE_2023' in r.stderr and not os.path.exists(o), r.stderr
@pytest.mark.skipif(not os.path.exists(B38), reason='sample absent')
def test_2023_multipartition_refused():
    """2023 seed with two element partitions (Arch_Link /9 + /10): no Revit twin of that layout, refused even with both opt-ins, nothing written.
    Both Autodesk 2023 multi-partition samples (36 with its empty /57, 38) also hold design options, which refuse first: this pins fail-closed
    only; the partition gate itself has no reachable sample"""
    o = tempfile.mktemp(suffix='.rvt'); r = run(B38, o, {'RVTBALLET_DUP_OWNER_TYPE': '1', 'RVTBALLET_DUP_OWNER_TYPE_2023': '1'}, eid='1', name='X t23')
    assert r.returncode and 'REFUSED' in r.stderr and not os.path.exists(o), r.stderr
A31 = os.path.expanduser('~/rvt-research/corpus/2022/31_rst_advanced_sample_project.rvt')
@pytest.mark.skipif(not os.path.exists(A31), reason='sample absent')
def test_2022_needs_its_own_optin():
    """c3x-opusdiag 12-05: Revit 2022 uses the 2023 new-partition layout (Revit twin q113; product case112 VM PASS on one sample); the 2023
    opt-in alone must not enable 2022"""
    o = tempfile.mktemp(suffix='.rvt'); r = run(A31, o, {'RVTBALLET_DUP_OWNER_TYPE': '1', 'RVTBALLET_DUP_OWNER_TYPE_2023': '1'}, eid='59331', name='X t22')
    assert r.returncode and 'RVTBALLET_DUP_OWNER_TYPE_2022' in r.stderr and not os.path.exists(o), r.stderr
