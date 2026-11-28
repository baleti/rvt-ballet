import struct, sys, os, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'tools'))
from rvt_linkadd_u32 import latest_append_after_tail_u32 as A, elemtable_append_28 as E
def test_list_append_and_count():
    p = b'\xaa' * 8 + struct.pack('<IIII', 3, 10, 20, 30) + b'\x11\x22\xe1\xff' + b'\xbb' * 8
    q, n = A(p, 30, 40); assert n == 1
    assert q == b'\xaa' * 8 + struct.pack('<IIIII', 4, 10, 20, 30, 40) + b'\x11\x22\xe1\xff' + b'\xbb' * 8
def test_non_tail_untouched():
    p = struct.pack('<IIII', 3, 10, 30, 40)
    assert A(p, 30, 50) == (p, 0)
def test_single_entry_list():
    p = b'\x00' * 8 + struct.pack('<II', 1, 77)
    assert A(p, 77, 99)[0] == b'\x00' * 8 + struct.pack('<III', 2, 77, 99)
def _tab(n, last):
    return b'\x01\x00' + struct.pack('<I', n) + b''.join(struct.pack('<IIIIIII', i, i, 5, 5, 5, 0, 0xffffffff) for i in range(1, n + 1)) + b'\0' * 11 + struct.pack('<I', last) + b'\0' * 4
def test_elemtable_rows_and_trailer():
    t = E(_tab(3, 3), [(10, 7, 7), (11, 7, 0xffffffff)])
    assert struct.unpack_from('<I', t, 2)[0] == 5 and len(t) == len(_tab(5, 11))
    assert struct.unpack_from('<I', t, len(t) - 8)[0] == 11
    assert t[6 + 28 * 3:6 + 28 * 4] == struct.pack('<IIIIIII', 10, 10, 7, 7, 7, 0, 0xffffffff)
def test_elemtable_refuses_low_id_and_bad_trailer():
    with pytest.raises(ValueError): E(_tab(3, 3), [(3, 1, 1)])
    with pytest.raises(ValueError): E(_tab(3, 3) + b'x', [(9, 1, 1)])
