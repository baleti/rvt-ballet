"""c2x-opusmoves 2026-11-27: a delete survivor whose header parent lists lose exactly the deleted ids (Revit's own delete does this, twin
opus_delroom26 survivor 76001) is explained by manifest header_parent_drops; any other header-list change on it stays refused.
Synthetic bytes only: a header-list body = some prefix, a u32-counted 8-byte id list, a suffix."""
import struct, sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from savegate.adapters import _hl_parent_drop_ok as ok

def body(ids, pre=b'\x10\x00\xab\xcd', post=b'\x01\x02\x03'):
    return pre + struct.pack('<I', len(ids)) + b''.join(struct.pack('<Q', i) for i in ids) + post

def test_exact_drop_accepted():
    assert ok(body([5, 303693, 9]), body([5, 9]), [303693])
    assert ok(body([303693]), body([]), [303693])
    two = body([7, 303693]) + body([303693, 8])
    assert ok(two, body([7]) + body([8]), [303693, 303693])

def test_other_changes_refused():
    a = body([5, 303693, 9])
    assert not ok(a, body([5, 9], post=b'\x01\x02\x04'), [303693])      # another byte flipped
    assert not ok(a, body([5, 303693]), [303693])                         # another id removed than declared
    assert not ok(a, a[:4] + struct.pack('<I', 3) + a[8:16] + a[24:], [303693])   # count not lowered
    assert not ok(a, body([5, 9]), [])                                   # nothing declared
    assert not ok(a, body([5, 9]), [303693, 303693])                     # declared twice, removed once
    assert not ok(a, body([9, 5]), [303693])                             # reordered
    assert not ok(body([303693, 7]) + body([303693]), body([7]) + body([303693]), [303693, 303693])

def test_id_outside_a_counted_list_refused():
    a = b'\x00' * 4 + struct.pack('<Q', 303693) + body([1])
    assert not ok(a, b'\x00' * 4 + body([1]), [303693])
