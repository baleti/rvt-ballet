"""c3x-opusdiag 2026-11-29: rvt_add_link silently replaced an existing output file, and with OUT a symbolic link its realpath() target
(possibly another model) was replaced by the build. Both are refused now before anything is read; synthetic files only, fast."""
import os, subprocess, sys, tempfile
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); T = os.path.join(H, 'tools', 'rvt_add_link.py')

def _run(seed, out, env=None):
    e = dict(os.environ); e.pop('RVT_ADD_OVERWRITE', None); e.update(env or {})
    return subprocess.run([sys.executable, T, seed, out, '--src', '1', '--same-file'], capture_output=True, text=True, env=e, timeout=300)

def _seed(d):
    p = os.path.join(d, 's.rvt'); open(p, 'wb').write(b'not a revit file'); return p

def test_existing_output_refused_and_kept():
    d = tempfile.mkdtemp(); o = os.path.join(d, 'o.rvt'); open(o, 'wb').write(b'keep')
    r = _run(_seed(d), o)
    assert r.returncode and 'already exists' in r.stderr, r.stderr[-400:]
    assert open(o, 'rb').read() == b'keep'

def test_symlink_output_refused_target_kept():
    d = tempfile.mkdtemp(); other = os.path.join(d, 'other_model.rvt'); open(other, 'wb').write(b'other')
    o = os.path.join(d, 'o.rvt'); os.symlink(other, o)
    r = _run(_seed(d), o, {'RVT_ADD_OVERWRITE': '1'})      # even with overwrite allowed, never write through a link
    assert r.returncode and 'symbolic link' in r.stderr, r.stderr[-400:]
    assert open(other, 'rb').read() == b'other' and os.path.islink(o)

def test_dangling_symlink_output_refused():
    d = tempfile.mkdtemp(); o = os.path.join(d, 'o.rvt'); os.symlink(os.path.join(d, 'missing.rvt'), o)
    r = _run(_seed(d), o)
    assert r.returncode and 'symbolic link' in r.stderr and not os.path.exists(os.path.join(d, 'missing.rvt'))

def test_dup_owner_type_dangling_symlink_refused_up_front():
    """rvt_dup_owner_type checked os.path.exists(out): a dangling symlink passed and was refused only after the whole build"""
    d = tempfile.mkdtemp(); o = os.path.join(d, 'o.rvt'); os.symlink(os.path.join(d, 'missing.rvt'), o)
    e = dict(os.environ, RVTBALLET_DUP_OWNER_TYPE='1')
    r = subprocess.run([sys.executable, os.path.join(H, 'tools', 'rvt_dup_owner_type.py'), _seed(d), o, '1', 'X'], capture_output=True, text=True, env=e, timeout=300)
    assert r.returncode and 'already exists' in r.stderr, r.stderr[-400:]
    assert os.path.islink(o) and not os.path.exists(os.path.join(d, 'missing.rvt'))
