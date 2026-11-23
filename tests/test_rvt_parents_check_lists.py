"""rvt_parents_check covers all three ElementParents lists (synthetic, no model files).
Site 2026 (c3x-opusjudge 2026-11-23): a new wall whose deletion list was Revit's but whose regenOnly/appearance lists were
copied from a template ([30] / [30, 441466, 30]) was still dropped by Revit 2026. The check must flag a missing parent in
any of the three lists and a list that is not strictly ascending; Revit-shaped headers pass."""
import os, sys, types

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))

SEED_IDS = [30, 18015, 118390, 441466, 944964]
NEW = 1384721


def _fake(hlog, w=8):
    class M:
        def __init__(self, ids): self.ids = ids
    wl = types.ModuleType('wledit')
    wl.Editor = lambda path: types.SimpleNamespace(m=M(list(SEED_IDS)))
    gen = types.ModuleType('rvtgen')

    class Gen:
        def __init__(self, path): self.e = types.SimpleNamespace(m=M(SEED_IDS + [NEW])); self.W = w
        def template(self, t):      # real list bytes (u32 count + w-byte ids, the checker reads these) and the logged value text
            hdr = b''; log = []
            for k, v in hlog.items():
                b = len(v).to_bytes(4, 'little') + b''.join((i % (1 << (8 * w))).to_bytes(w, 'little') for i in v)
                log.append(('ElementParents.' + k, len(hdr), len(hdr) + len(b), ' '.join('EID(%d)' % i for i in v))); hdr += b
            return {'hdr': hdr, 'hlog': log}
    gen.Gen = Gen
    sys.modules['wledit'] = wl; sys.modules['rvtgen'] = gen
    import rvt_parents_check
    return rvt_parents_check.check('seed', 'out')[1]


REVIT = {'m_deletion': [30, 118390, 441466, 944964, NEW], 'm_regenOnly': [18015], 'm_appearanceParents': [30, 18015, 441466]}


def test_revit_shaped_header_passes():
    assert _fake(REVIT) == []


def test_template_appearance_list_flagged():
    h = dict(REVIT, m_regenOnly=[30], m_appearanceParents=[30, 441466, 30])
    bad = _fake(h)
    assert any('appearance list has a duplicate id' in w for _, w in bad), bad


def test_unsorted_clone_list_passes():
    # 2022 rst beamlone clone (Revit 2022 VM PASS): template self id swapped for the larger new id leaves the list unsorted
    assert _fake(dict(REVIT, m_deletion=[30, 118390, NEW, 441466, 944964])) == []


def test_missing_regen_parent_flagged():
    bad = _fake(dict(REVIT, m_regenOnly=[77777]))
    assert any('regenOnly parent 77777 does not exist' in w for _, w in bad), bad


def test_dangling_deletion_parent_still_flagged():
    bad = _fake(dict(REVIT, m_deletion=[0, 441466, 944964, 30, NEW]))
    assert any('deletion parent 0 does not exist' in w for _, w in bad), bad


def test_builtin_negative_ids_are_revit_shaped():
    # Revit's own Site 2026 headers: regenOnly [-7109, 146468] (stored unsigned), deletion with built-in parents
    neg = (1 << 64) - 7109
    assert _fake(dict(REVIT, m_regenOnly=[neg, 18015], m_deletion=[(1 << 64) - 2, 30, 118390, 441466, 944964, NEW])) == []


def test_builtin_ids_in_4_byte_years():
    # 2020 rst colpair (VM PASS): deletion [-12 stored as 4294967284, ...]; 4-byte ids in 2020-2023
    h = dict(REVIT, m_deletion=[(1 << 32) - 12, 30, 118390, 441466, 944964, NEW])
    assert _fake(h, w=4) == []


def test_gate_removes_output_and_refuses(tmp_path):
    out = tmp_path / 'o.rvt'; out.write_bytes(b'x')
    _fake(dict(REVIT, m_appearanceParents=[30, 441466, 30]))
    import rvt_parents_check
    os.environ.pop('RVT_ADD_PARENTS_FORCE', None)
    try:
        rvt_parents_check.gate('seed', str(out)); raise AssertionError('gate accepted a bad header')
    except SystemExit as e:
        assert 'REFUSED' in str(e) and not out.exists()


def test_gate_keeps_good_output(tmp_path):
    out = tmp_path / 'o.rvt'; out.write_bytes(b'x')
    _fake(REVIT)
    import rvt_parents_check
    assert rvt_parents_check.gate('seed', str(out)) == [] and out.exists()


def test_gate_never_deletes_the_seed(tmp_path):
    f = tmp_path / 'model.rvt'; f.write_bytes(b'original')
    _fake(dict(REVIT, m_appearanceParents=[30, 441466, 30]))
    import rvt_parents_check
    os.environ.pop('RVT_ADD_PARENTS_FORCE', None)
    try: rvt_parents_check.gate(str(f), str(f)); raise AssertionError('gate accepted a bad header')
    except SystemExit as e: assert 'REFUSED' in str(e)
    assert f.exists(), 'gate deleted the input file'
