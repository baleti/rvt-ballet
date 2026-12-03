"""Isolated straight wall end-extension patch (research building block, NOT wired into edit.py yet).

Derived from two Revit-made witnesses (2025, isolated wall along +x, joins 0/0, nothing hosted):
Revit changes exactly one element; in its record and item every double equal to the old
length L becomes L+d, -L becomes -(L+d), and the absolute end x becomes x+d (3-4 copies of the
outline max).  Stamp bytes (record 0,1,12-15; item 8-11) are re-stamped by the writer afterwards.
Hazard seen in witness 1: when L equals the wall height (or any other stored double) a blanket
replacement over-replaces, so ambiguity is refused.
"""
import struct

REC_SUBS, ITEM_SUBS = 5, 53          # counts observed with distinct length/height (L=10, h=6)


class ResizeRefused(Exception):
    pass


def _count(buf, v):
    o = struct.pack('<d', v)
    n = i = 0
    while True:
        i = buf.find(o, i)
        if i < 0:
            return n
        n += 1
        i += 8


def _sub(buf, pairs):
    b = bytearray(buf)
    for old, new in pairs:
        o, nw = struct.pack('<d', old), struct.pack('<d', new)
        i = 0
        while True:
            i = bytes(b).find(o, i)
            if i < 0:
                break
            b[i:i + 8] = nw
            i += 8
    return bytes(b)


def resize_wall_end(rec, item, length, end_x, dlen, height):
    """Return (rec', item') with the wall end moved by dlen along +x. Raises ResizeRefused when ambiguous."""
    import math
    if not all(math.isfinite(v) for v in (length, end_x, dlen, height)) or length <= 0 or length + dlen <= 0:
        raise ResizeRefused('non-finite or non-positive length')
    if dlen == 0:
        raise ResizeRefused('zero change')
    if dlen < 0 or dlen < 1e-4:
        raise ResizeRefused('only extension (+d >= 1e-4 ft) is Revit-witnessed; shortening and sub-tolerance changes are refused')
    if height in (length, -length, end_x) or abs(height) == length:
        raise ResizeRefused('wall height equals length/end x: replacement would be ambiguous')
    if length + dlen in (height, end_x + dlen):
        raise ResizeRefused('new length collides with another stored value')
    olds = {length, -length, end_x}
    news = {length + dlen, -(length + dlen), end_x + dlen}
    if (olds - {length, -length, end_x}) or (news & olds) or abs(dlen) > 1e4 or length + dlen < 0.01:
        # sequential replacement would re-replace a freshly written value (e.g. L+d == old end x), or the wall would be shorter than 0.01 ft / the change absurd
        raise ResizeRefused('new value collides with an old stored value, new length < 0.01 ft or |dlen| > 10000: replacement would be ambiguous')
    if _count(rec, length) + _count(rec, -length) + _count(rec, end_x) != REC_SUBS:
        raise ResizeRefused('record layout not the witnessed one')
    pairs = [(length, length + dlen), (-length, -(length + dlen)), (end_x, end_x + dlen)]
    return _sub(rec, pairs), _sub(item, pairs)
