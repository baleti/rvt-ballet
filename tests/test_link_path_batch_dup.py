"""Two set_link_path ops in one batch must not put two link types on one path (case variant). Needs the local Autodesk HVAC 2024 seed."""
import os, sys, pytest
SEED = os.path.expanduser('~/c5x-link/al/seed.rvt')
pytestmark = pytest.mark.skipif(not os.path.exists(SEED), reason='local seed missing')

def test_batch_duplicate_path_refused():
    os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; os.environ['RVTBALLET_ENABLE_LINKPATH'] = '1'
    for p in ('~/rvt-research', '~/rvt-research/write-lab', '~/rvt-research/edit-lab'): sys.path.insert(0, os.path.expanduser(p))
    from rvtballet import edit
    buf = open(SEED, 'rb').read()
    with pytest.raises(Exception, match='same edit batch'):
        edit.apply(buf, [{'op': 'set_link_path', 'eid': 1364212, 'value': 'C:\\x\\p.rvt'}, {'op': 'set_link_path', 'eid': 1367753, 'value': 'c:\\X\\P.rvt'}])


def test_nfd_and_case_variants_of_existing_path_refused():
    import unicodedata
    os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; os.environ['RVTBALLET_ENABLE_LINKPATH'] = '1'
    for p in ('~/rvt-research', '~/rvt-research/write-lab', '~/rvt-research/edit-lab'): sys.path.insert(0, os.path.expanduser(p))
    from rvtballet import edit
    B = 'C:\\wl\\Caf\u00e9 Link.rvt'
    out = edit.apply(open(SEED, 'rb').read(), [{'op': 'set_link_path', 'eid': 1367753, 'value': B}]); out = out[0] if isinstance(out, tuple) else out
    for v in (unicodedata.normalize('NFD', B), 'c:\\WL\\CAF\u00c9 LINK.rvt'):
        with pytest.raises(Exception, match='already points at'):
            edit.apply(out, [{'op': 'set_link_path', 'eid': 1364212, 'value': v}])


def test_chained_path_edits_on_one_type_equal_direct_edit():
    """path A, then longer path B, then unload == path B + unload (second edit's offset shift handled)."""
    os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; os.environ['RVTBALLET_ENABLE_LINKPATH'] = '1'
    for p in ('~/rvt-research', '~/rvt-research/write-lab', '~/rvt-research/edit-lab'): sys.path.insert(0, os.path.expanduser(p))
    from rvtballet import edit
    buf = open(SEED, 'rb').read(); B = 'C:\\wl\\Much Longer Name Here B.rvt'
    f = lambda r: r[0] if isinstance(r, tuple) else r
    chained = f(edit.apply(buf, [{'op': 'set_link_path', 'eid': 1364212, 'value': 'C:\\wl\\A.rvt'}, {'op': 'set_link_path', 'eid': 1364212, 'value': B}, {'op': 'set_link_load', 'eid': 1364212, 'value': False}]))
    direct = f(edit.apply(buf, [{'op': 'set_link_path', 'eid': 1364212, 'value': B}, {'op': 'set_link_load', 'eid': 1364212, 'value': False}]))
    assert chained == direct
