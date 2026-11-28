"""rvt_linkadd_u32.py: stream helpers for a Revit link add on 2021-2023 files (u32 element ids, 28-byte ElemTable rows).
Offline research, NOT wired to a save path. Pure functions on DECOMPRESSED payloads.
Measured on Revit-made pairs la21/la22/la23 (c1x-rvtlink 2026-11-28): 3+1 id lists found for an instance+companion pair; ElemTable rows (id,id,q,q,y,0,ffffffff)."""
import struct
def latest_append_after_tail_u32(p, tail_id, new_id):
    """for every id list [u32 count][u32 ids ascending] whose LAST entry is tail_id: append new_id, bump count. Returns (payload, lists changed)."""
    key = struct.pack('<I', tail_id); cuts = []; i = p.find(key)
    while i != -1:
        q = i; n = 1; prev = tail_id
        while i >= 4 and q >= 4:
            if struct.unpack_from('<I', p, q - 4)[0] == n: cuts.append((q - 4, i + 4, n)); break
            v = struct.unpack_from('<I', p, q - 4)[0]
            if v == 0 or v >= prev or v >= 2 ** 24 or n > 100000 or q < 8: break
            prev = v; q -= 4; n += 1
        i = p.find(key, i + 4)
    out = bytearray(); pos = 0
    for c, end, n in cuts: out += p[pos:c] + struct.pack('<I', n + 1) + p[c + 4:end] + struct.pack('<I', new_id); pos = end
    out += p[pos:]; return bytes(out), len(cuts)
def elemtable_append_28(p, rows):
    """rows = [(id, q, y)] ascending ids above the current last id; 28-byte rows, 19-byte trailer whose u32 at +11 is the last id"""
    n = struct.unpack_from('<I', p, 2)[0]; end = 6 + 28 * n; tail = bytearray(p[end:])
    if len(tail) != 19: raise ValueError('unexpected ElemTable trailer length %d' % len(tail))
    last = struct.unpack_from('<I', tail, 11)[0]; out = bytearray(p[:end])
    for i, q, y in rows:
        if i <= last: raise ValueError('new id %d not above current last id %d' % (i, last))
        out += struct.pack('<IIIIIII', i, i, q, q, y, 0, 0xffffffff); last = i
    struct.pack_into('<I', out, 2, n + len(rows)); struct.pack_into('<I', tail, 11, last); return bytes(out + tail)
