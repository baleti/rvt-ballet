"""rvt_incr_append.py: DocumentIncrementTable edit for ONE added increment (pure function on the DECOMPRESSED payload).
Derived from two Revit-made pairs (see ~/demo-state/rvt-edit/linkadd-layout.md). Offline research helper, NOT wired to any save path.
  increment_append(payload, n_new_ids, time_word) -> payload'
Self test: python3 rvt_incr_append.py PAIR_BEFORE.rvt PAIR_AFTER.rvt N_NEW_IDS  (compares everything except the clock word)"""
import struct, sys
M = bytes.fromhex('07000000ffffffff'); REC = bytes.fromhex('01000000ffffffff')
def _u(b, o): return struct.unpack_from('<I', b, o)[0]
def _p(b, o, v): struct.pack_into('<I', b, o, v & 0xffffffff)
def _section(p, start, end, n_ids, t, last_end_is_pad):
    i = p.rfind(REC, start, end)
    if i < 0: raise ValueError('no record marker')
    old = bytes(p[i:end]); new = bytearray(old)
    _p(new, 8, _u(new, 8) + n_ids); _p(new, 28, _u(new, 28) + 1); _p(new, 32, _u(new, 32) + 1); _p(new, 40, t)
    seq = _u(new, 44); _p(new, 44, seq + 1); _p(new, 48, _u(new, 48) + n_ids)
    for o in (52, 56, 60, 64, 68, 72, 76, 80, 84, 88, 96): _p(new, o, _u(new, o) + 1)
    if len(new) >= 105 and _u(new, 101): _p(new, 101, _u(new, 101) + 1)
    prev = bytearray(old[:101]); prev[0] = 2; _p(prev, 48, 0)
    prev = prev[:12] + struct.pack('<II', seq, 0) + prev[12:]
    return i, end, bytes(prev), bytes(new), seq
def increment_append(p, n_ids, t):
    p = bytearray(p); k = p.find(M, 7)
    if k < 0 or p[:2] != b'\x03\x05': raise ValueError('not an increment table')
    out = bytearray(p[:6]); parts = []
    i1, e1, prev1, new1, seq = _section(p, 6, k, n_ids, t, False)
    i2, e2, prev2, new2, _ = _section(p, k, len(p), n_ids, t, True)
    res = p[:i1] + prev1 + new1 + p[e1:i2] + prev2 + new2 + p[e2:]
    _p(res, 2, _u(res, 2) + 1)
    return bytes(res)
if __name__ == '__main__':
    import olefile; sys.path.insert(0, '~/rvt-research'); import rvtfmt
    g = lambda f: rvtfmt.inflate_stream(olefile.OleFileIO(f).openstream('Global/DocumentIncrementTable').read())[1]
    a, b = g(sys.argv[1]), g(sys.argv[2]); n = int(sys.argv[3])
    r = increment_append(a, n, 0)
    print(len(a), len(b), len(r), 'equal' if r == b else 'differs at %s' % [i for i in range(min(len(r), len(b))) if r[i] != b[i]][:20])
