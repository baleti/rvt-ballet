"""rvt_layout_guard.atomic_commit (the commit of 9 ADD generators: level/grid/text/sheet/view/floor/column) refuses an
output whose new elements fail rvt_parents_check and leaves neither OUT nor OUT.part; a clean output is renamed into place
(synthetic: fake commit, reader and checker; no model files)."""
import os, sys, types

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
import rvt_layout_guard as LG


class G:
    def commit(self, p): open(p, 'wb').write(b'rvt')


def _run(tmp_path, bad):
    sys.modules['rvt_geometry'] = types.SimpleNamespace(file_geometry_index=lambda p: [1])
    sys.modules['rvt_parents_check'] = types.SimpleNamespace(check=lambda base, out: ([7], bad))
    from rvtballet import save as _S; _ws0 = _S.worksharing_state; _S.worksharing_state = lambda buf: 'Not enabled'      # synthetic base bytes: atomic_commit's workshared refusal fails closed on unreadable files
    base = tmp_path / 'base.rvt'; base.write_bytes(b'b'); out = tmp_path / 'out.rvt'
    os.environ.pop('RVT_ADD_PARENTS_FORCE', None)
    try: LG.atomic_commit(G(), str(out), str(base)); return out, None
    except SystemExit as e: return out, str(e)
    finally: _S.worksharing_state = _ws0


def test_bad_parents_refused_nothing_written(tmp_path):
    out, err = _run(tmp_path, [(7, 'appearance list has a duplicate id ([30])')])
    assert err and 'REFUSED' in err and not out.exists() and not os.path.exists(str(out) + '.part')


def test_clean_output_written(tmp_path):
    out, err = _run(tmp_path, [])
    assert err is None and out.read_bytes() == b'rvt'


def test_never_in_place_even_under_O(tmp_path):
    # the base == out guard was an assert (dropped by python -O); a hard link to the base must be refused too
    import subprocess
    base = tmp_path / 'b.rvt'; base.write_bytes(b'original'); link = tmp_path / 'l.rvt'; os.link(base, link)
    code = ("import sys,types; sys.path.insert(0,%r); sys.modules['rvt_geometry']=types.SimpleNamespace(file_geometry_index=lambda p:[1]);"
            "import rvt_layout_guard as LG\nclass G:\n  def commit(self,p): open(p,'wb').write(b'NEW')\n"
            "for o in (%r, %r):\n  try: LG.atomic_commit(G(), o, %r); print('WROTE', o)\n  except SystemExit as e: print('REFUSED', o)\n") % (
        os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'), str(base), str(link), str(base))
    r = subprocess.run([sys.executable, '-O', '-c', code], capture_output=True, text=True, env=dict(os.environ, RVT_ADD_OVERWRITE='1', RVT_ADD_PARENTS_FORCE='1'))      # isolate the in-place guard from the parents gate
    assert 'WROTE' not in r.stdout and r.stdout.count('REFUSED') == 2, r.stdout + r.stderr
    assert base.read_bytes() == b'original'
