"""c4x-opusyears 168: _delete_roombounding_refuse returned (allowed the delete) when the element could not be traced, so a room-bounding
element whose record the decoder cannot trace was deleted in a file with rooms (stale room areas, VM twin c7x j131). Now: untraceable,
or an m_roomBounding field that is not one byte, refuses when the file has rooms; files without rooms and non-bounding (0) elements pass.
Synthetic stubs, no model file. Fails without the fix (untraceable case accepted)."""
import os, sys, types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtballet import edit


def _ed(log=None, body=b'', boom=False):
    def trace(e):
        if boom: raise RuntimeError('undecodable record')
        return (None, None, {'class': 'Wall'}, log)
    return types.SimpleNamespace(g=types.SimpleNamespace(e=types.SimpleNamespace(trace=trace)), src=os.devnull, _body=body)


def _run(ed, rooms):
    def rr(_ed):
        if rooms: raise edit.EditError('this file has 3 room/space element(s): Revit recomputes their boundaries, area and volume when Room Bounding changes')
    o_rr, o_b = edit._roombound_rooms_refuse, edit._body
    edit._roombound_rooms_refuse = rr; edit._body = lambda e, i: e._body
    try:
        edit._delete_roombounding_refuse(ed, 5, 'Wall'); return 'accepted'
    except edit.EditError: return 'refused'
    finally: edit._roombound_rooms_refuse, edit._body = o_rr, o_b


def test_untraceable_with_rooms_refused():
    assert _run(_ed(boom=True), rooms=True) == 'refused'


def test_untraceable_without_rooms_passes():
    assert _run(_ed(boom=True), rooms=False) == 'accepted'


def test_wide_field_with_rooms_refused():
    assert _run(_ed([(0, 'HostObj.m_roomBounding', 0, 4, '1')], b'\x01\x00\x00\x00'), rooms=True) == 'refused'


def test_bounding_and_nonbounding():
    lg = [(0, 'HostObj.m_roomBounding', 0, 1, '1')]
    assert _run(_ed(lg, b'\x01'), rooms=True) == 'refused'
    assert _run(_ed(lg, b'\x00'), rooms=True) == 'accepted'
    assert _run(_ed(lg, b'\x01'), rooms=False) == 'accepted'
