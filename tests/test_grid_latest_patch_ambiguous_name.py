"""patch_grid must refuse (not guess) when the Latest grid name-counter grammar matches twice (HVAC 2024: entries '1' and '0'), and accept the unique single-letter case. Synthetic bytes only."""
import struct, sys, os, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'tools'))
import rvt_level_latest_patch as P

def entry(ch): return b'\xff' * 8 + b'\x01\0\0\0' + ch.encode() + b'\0\xb8\x7a\xe1\xff\xff'

def raw(chars):
    levels, grids = [1000, 1001], [2000, 2001, 2002]
    c = [1000, 1001] + [3000 + i for i in range(60)]
    b = b'\xaa' * 16 + struct.pack('<I', len(grids)) + b''.join(struct.pack('<Q', g) for g in grids) + b'\xbb' * 16
    b += b'\x01\0\0\0' + struct.pack('<I', len(c)) + b''.join(struct.pack('<Q', x) for x in c) + b'\xcc' * 16
    for ch in chars: b += entry(ch)
    return b, levels, grids

def test_unique_single_letter_accepted():
    r, lv, gr = raw('D'); out, ops = P.patch_grid(r, lv, gr, 2003, 'E')
    assert len(out) == len(r) + 16 and b'\x01\0\0\0E\0' in out

def test_two_matches_refused():
    r, lv, gr = raw('DB')
    with pytest.raises(AssertionError): P.patch_grid(r, lv, gr, 2003, 'E')
