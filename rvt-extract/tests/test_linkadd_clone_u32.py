import os, sys, subprocess, struct, zlib, pytest
T = os.path.join(os.path.dirname(__file__), '..', 'tools', 'rvt_linkadd_clone_u32.py')
SRC = os.path.expanduser('~/c5x-link/fl/la22_noop.rvt')
def run(*a): return subprocess.run([sys.executable, T, *map(str, a)], capture_output=True, text=True)
def test_requires_experimental_flag(tmp_path):
    r = run('x.rvt', tmp_path / 'o.rvt', '--inst', 1); assert r.returncode == 1 and 'experimental' in r.stderr + r.stdout and not (tmp_path / 'o.rvt').exists()
def test_junk_refused(tmp_path):
    s = tmp_path / 's.rvt'; s.write_bytes(b'junk'); r = run(s, tmp_path / 'o.rvt', '--inst', 1, '--experimental')
    assert r.returncode == 1 and 'Traceback' not in r.stderr and not (tmp_path / 'o.rvt').exists()
def test_2022_copy_structure(tmp_path):
    if not os.path.exists(SRC): pytest.skip('local Revit-made 2022 file absent')
    o = tmp_path / 'o.rvt'; r = run(SRC, o, '--inst', 1250030, '--experimental', '--clock', 0)
    assert r.returncode == 0, r.stdout + r.stderr
    sys.path.insert(0, os.path.dirname(T)); sys.path[:0] = [os.path.expanduser(x) for x in ('~/rvt-research', '~/rvt-research/write-lab', '~/src/rvt-ballet')]
    import olefile, rvtw, rvt_linkadd_clone_u32 as C
    f = olefile.OleFileIO(str(o)); pa = [s[1] for s in f.listdir() if s[0] == 'Partitions'][0]
    H, R, Z, _, _ = C.lists(C.cat(rvtw.Stream(f.openstream('Partitions/' + pa).read()).payload))
    p = C.cat(rvtw.Stream(f.openstream('Partitions/' + pa).read()).payload)
    for i in (1474603, 1474604):
        assert i in H and i in R and i in Z
        a = p[R[i][0]:R[i][1]]; L = struct.unpack_from('<I', a, 8)[0]; assert zlib.adler32(a[12:12 + L]) == struct.unpack_from('<I', a, 4)[0]
def test_hostile_ids_refused(tmp_path):
    if not os.path.exists(SRC): pytest.skip('local Revit-made 2022 file absent')
    for n1 in (1, 1250030, 2 ** 24 + 5):
        o = tmp_path / ('o%d.rvt' % n1); r = run(SRC, o, '--inst', 1250030, '--experimental', '--new1', n1, '--new2', n1 + 1)
        assert r.returncode == 1 and not o.exists()
def test_2021_giant_first_record_new_member(tmp_path):
    s = os.path.expanduser('~/c5x-link/fl/la21_noop.rvt')
    if not os.path.exists(s): pytest.skip('local Revit-made 2021 file absent')
    o = tmp_path / 'o.rvt'; r = run(s, o, '--inst', 1250030, '--experimental', '--clock', 0)
    assert r.returncode == 0, r.stdout + r.stderr
    sys.path[:0] = [os.path.expanduser(x) for x in ('~/rvt-research', '~/rvt-research/write-lab')]
    import wledit
    ed = wledit.Editor(str(o)); pt = ed.part([k for k in ed.m.c.streams() if k.startswith('Partitions/')][0])
    assert pt.n == 370 and len(pt.mem[17]['raw']) == 131084      # Revit's own layout in la21_added: a new member before the member that starts with the giant record
def test_v23_refused_known_bad(tmp_path):
    o = tmp_path / 'o.rvt'; r = run(SRC, o, '--inst', 1250030, '--experimental', '--v23')
    assert r.returncode == 1 and 'known BAD' in r.stderr + r.stdout and not o.exists()
@pytest.mark.parametrize('inst', [1457000, 1316567])
def test_non_link_source_record_refused(tmp_path, inst):
    if not os.path.exists(SRC): pytest.skip('local Revit-made 2022 file absent')
    o = tmp_path / 'o.rvt'; r = run(SRC, o, '--inst', inst, '--experimental')
    assert r.returncode == 1 and 'REFUSED' in r.stderr + r.stdout and not o.exists()
def test_never_modifies_input_same_path_symlink_hardlink(tmp_path):
    import hashlib, shutil
    if not os.path.exists(SRC): pytest.skip('local Revit-made 2022 file absent')
    s = tmp_path / 's.rvt'; shutil.copy(SRC, s); h = lambda: hashlib.sha256(s.read_bytes()).hexdigest(); before = h()
    (tmp_path / 'sl.rvt').symlink_to(s); os.link(s, tmp_path / 'hl.rvt')
    for name in ('s.rvt', 'sl.rvt', 'hl.rvt'):
        run(s, tmp_path / name, '--inst', 1250030, '--experimental', '--force', '--clock', 0)
        assert h() == before, name
