"""c5x-rvtlink: set_link_load (opt-in RVTBALLET_ENABLE_LINKLOAD=1). Autodesk 2026 Snowdon Structural sample: unload the Electrical link type 805013
= exactly the bytes of the Revit 2026 VM-verified output (now unl26s with the extents stub, c6x-opusfams 2026-12-03; reload of the stubbed type is refused);
2020 file, multi-partition link type, non-link element and non-bool value are refused. Needs the local sample files (skips otherwise)."""
import os, sys, pytest
A = next((p for p in (os.path.expanduser('~/rvtfix/corpus/2026/55_Snowdon_Towers_Sample_Structural.rvt'), '/srv/tank/archives/remote-host-scratch-2026-11-25/c2x-tmp/ip25/2026_55_Snowdon_Towers_Sample_Structural.rvt') if os.path.exists(p)), ''); V = os.path.expanduser('~/c5x-link/w/unl26e_unload.rvt')
B = os.path.expanduser('~/rvt-samples/2020_1_HYPERLOOP_MASTER.rvt')
pytestmark = pytest.mark.skipif(not all(os.path.exists(x) for x in (A, V, B)), reason='needs local samples')

def test_link_load(monkeypatch):
    monkeypatch.setenv('RVTBALLET_ENABLE_LINKLOAD', '1'); monkeypatch.setenv('RVTBALLET_EDIT_BACKEND', 'rvtedit')
    from rvtballet import edit
    buf = open(A, 'rb').read()
    with pytest.raises(edit.EditError): edit.validate_op({'op': 'set_link_load', 'eid': 805013, 'value': 'no'})
    out = edit.apply(buf, [{'op': 'set_link_load', 'eid': 805013, 'value': False}])
    # c6x-opusfams 2026-12-03: the unload now also stubs the link's extents cache like Revit (OPUS-FAMS 46). The earlier pinned output (V, unl26e) kept the
    # linked model's bounding box in a fresh Revit session; this one is judge1 PASS (of_unloadstub_s2026) with bbox null, as Revit's own unload.
    import hashlib
    assert hashlib.sha256(out).hexdigest() == 'e2e8ad1793f178b15e006763ca00ae1bb3ed58b23298ad30ce6222c6e004ca06', 'differs from the Revit-verified unload output'
    with pytest.raises(edit.EditError, match='stub'): edit.apply(out, [{'op': 'set_link_load', 'eid': 805013, 'value': True}])      # reload of a stubbed type: refused (extents would stay empty)
    with pytest.raises(edit.EditError): edit.apply(buf, [{'op': 'set_link_load', 'eid': 1, 'value': False}])
    with pytest.raises(edit.EditError): edit.apply(open(B, 'rb').read(), [{'op': 'set_link_load', 'eid': 1, 'value': False}])
