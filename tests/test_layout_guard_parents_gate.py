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
    base = tmp_path / 'base.rvt'; base.write_bytes(b'b'); out = tmp_path / 'out.rvt'
    os.environ.pop('RVT_ADD_PARENTS_FORCE', None)
    try: LG.atomic_commit(G(), str(out), str(base)); return out, None
    except SystemExit as e: return out, str(e)


def test_bad_parents_refused_nothing_written(tmp_path):
    out, err = _run(tmp_path, [(7, 'appearance list has a duplicate id ([30])')])
    assert err and 'REFUSED' in err and not out.exists() and not os.path.exists(str(out) + '.part')


def test_clean_output_written(tmp_path):
    out, err = _run(tmp_path, [])
    assert err is None and out.read_bytes() == b'rvt'
