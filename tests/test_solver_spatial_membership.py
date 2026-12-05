# RVT_TEST_TIMEOUT=1800
"""solver rule G1/G1B (c5x-opussolvergeom): a FamilyInstance moved into another room gets the room Revit would store.

Revit twins (offline VM, Autodesk 2020 Residential): c7firm20, g1w20a, g1w20b. Each moved plumbing fixture changes ONLY its own
record: m_idRoom and the header ElementParents.m_deletion room entry (ids sorted). Before the solver the move was refused
(q98, no room geometry); with RVTBALLET_SOLVER_MEMBERSHIP=1 the solver derives the room from the stored plan topology.
Autodesk sample only; slow parts skip when the sample is not on this machine.
"""
import os, sys, struct, pytest

R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, R); sys.path.insert(0, os.path.join(R, 'solver'))
import spatial

SAMPLE = os.path.expanduser('~/rvt-research/corpus/2020/20_Residential_Sample_Project.rvt')


def test_deletion_list_rewrite_matches_revit_c7firm20():
    base = bytes.fromhex('050000001e00000076ce0100d6530200e3530200bb700200')      # [5][30, 118390, 152534, 152547, 159931]
    revit = bytes.fromhex('050000001e00000076ce0100d6530200e3530200b5700200')     # Revit after the move: room 159931 -> 159925
    assert spatial.deletion_list_rewrite(base, 159931, 159925) == revit


def test_deletion_list_rewrite_refuses_unknown_layouts():
    base = bytes.fromhex('050000001e00000076ce0100d6530200e3530200bb700200')
    with pytest.raises(spatial.Refusal): spatial.deletion_list_rewrite(base, 111, 159925)         # old room not in the list
    with pytest.raises(spatial.Refusal): spatial.deletion_list_rewrite(base[:-1], 159931, 159925)  # truncated
    unsorted = base[:4] + struct.pack('<5I', 30, 152534, 118390, 152547, 159931)
    with pytest.raises(spatial.Refusal): spatial.deletion_list_rewrite(unsorted, 159931, 159925)


def _move(eid, d, env):
    from rvtballet import edit
    old = {k: os.environ.get(k) for k in env}
    os.environ.update(env); os.environ.setdefault('RVTBALLET_EDIT_BACKEND', 'rvtedit')
    try: return edit.apply_full(open(SAMPLE, 'rb').read(), [edit.validate_op({'op': 'move', 'eid': eid, 'dx': d[0], 'dy': d[1], 'dz': d[2]})])[0]
    finally:
        for k, v in old.items():
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v


@pytest.mark.slow
@pytest.mark.skipif(not os.path.exists(SAMPLE), reason='Autodesk 2020 Residential sample not on this machine')
def test_cross_room_move_rewrites_room_like_revit(tmp_path):
    from rvtballet import edit
    with pytest.raises(edit.EditError): _move(152823, (3.00605, -6.272307, 0.0), {'RVTBALLET_SOLVER_MEMBERSHIP': '0'})   # q98 refusal without the solver
    out = _move(152823, (3.00605, -6.272307, 0.0), {'RVTBALLET_SOLVER_MEMBERSHIP': '1', 'RVTBALLET_SOLVER_G0': '1'})
    p = tmp_path / 'o.rvt'; p.write_bytes(out)
    import rvt_xcache
    X = rvt_xcache.get_x(str(p)); S = spatial.Spatial(str(p), X=X)
    assert S.stored_membership(152823) == (159923, None)              # Revit twin g1w20a stored 159923 (held-out, pre-registered)
    h = [v for k, v in X['eh'].items() if (k[0] if isinstance(k, tuple) else k) == 152823][0]
    dl = [spatial._eid(x) for x in spatial._obj(h['m_parents'])['m_deletion']]
    assert 159923 in dl and 159921 not in dl and dl == sorted(dl)


def test_deletion_list_remove_synthetic():
    base = bytes.fromhex('050000001e00000076ce0100d6530200e3530200bb700200')      # [5][30, 118390, 152534, 152547, 159931]
    assert spatial.deletion_list_remove(base, 159931) == bytes.fromhex('040000001e00000076ce0100d6530200e3530200')
    wide = struct.pack('<I3Q', 3, 30, 118390, 1390818)
    assert spatial.deletion_list_remove(wide, 118390) == struct.pack('<I2Q', 2, 30, 1390818)
    with pytest.raises(spatial.Refusal): spatial.deletion_list_remove(base, 111)
