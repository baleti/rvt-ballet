#!/usr/bin/env python3
"""rvt_bfi_episode.py: offline model of Revit's BasicFileInfo change on a save, derived from 28 Revit-made base->after pairs (Autodesk samples).
bfi_next(x, new_guid): (1) every occurrence of the document GUID (36-char UTF-16 text) is replaced by new_guid; (2) the u32 save counter after the
'ENU' locale string +1; (3) the same count as decimal text at three places (+1; a 9->10 carry also bumps the digit-count prefix, Revit 2022 twin).
Self-test: python3 rvt_bfi_episode.py BASE.rvt AFTER.rvt. Offline model only; not wired into any save path."""
import re, struct, sys
GUID = re.compile(rb'(?:[0-9a-f]\x00){8}-\x00(?:(?:[0-9a-f]\x00){4}-\x00){3}(?:[0-9a-f]\x00){12}')
ZERO = '00000000-0000-0000-0000-000000000000'.encode('utf-16le')
def bfi_next(x, new_guids):
    """new_guids: list of fresh GUID strings, one per DISTINCT old GUID in order of first appearance (Revit has 2: 8 occurrences, 2 distinct)."""
    x = bytes(x)
    x = bytes(x); order = []
    for m in GUID.finditer(x):
        if m.group(0) not in order and m.group(0) != ZERO: order.append(m.group(0))   # the all-zero GUID is kept by Revit (c4x 2026-11-09)
    assert len(order) == len(new_guids), 'distinct GUIDs %d != %d new' % (len(order), len(new_guids))
    y = x
    for g, n in zip(order, new_guids): y = y.replace(g, n.encode('utf-16le'))
    docs = order
    i = y.find(b'E\x00N\x00U\x00')      # strings here are length-prefixed and NOT 2-aligned
    assert i >= 0, 'no locale marker'
    j = i + 7
    y = bytearray(y); n = struct.unpack_from('<I', y, j)[0]; struct.pack_into('<I', y, j, n + 1)
    # the save count n also appears as decimal text: after its u32 length marker (digit count, e.g. 02 00 00 00 for '42'), after 'latest: ' and after 'Increments: '
    txt = str(n).encode('utf-16le'); nxt = str(n + 1).encode('utf-16le')
    # c3x-opusdiag 2026-12-05: a digit carry (9 -> 10, 99 -> 100) lengthens the three texts; Revit 2022 twin (Autodesk rst_advanced, save count
    # 9 -> 10) writes the length prefix as the NEW digit count (02 00 00 00 '10') and the free text block ('latest: 10', 'Increments: 10') runs
    # to the end of the stream without any enclosing length, so the stream simply grows by 2 bytes per text. Was refused before.
    ys = bytes(y); cnt = 0
    for pre, npre in ((struct.pack('<I', len(str(n))), struct.pack('<I', len(str(n + 1)))), ('latest: '.encode('utf-16le'),) * 2, ('Increments: '.encode('utf-16le'),) * 2):      # length prefix = digit count (Site 2026: '102' after 03 00 00 00; was hard-coded 2)
        k = ys.find(pre + txt)
        assert k >= 0, 'save-count text not found after %r' % pre
        ys = ys[:k] + npre + nxt + ys[k+len(pre)+len(txt):]; cnt += 1
    y = bytearray(ys)
    return bytes(y), docs
if __name__ == '__main__':
    sys.path[:0] = ['~/rvt-research/write-lab', '~/rvt-research']
    import adiff
    a, b = sys.argv[1:3]
    x = adiff.graw(a, 'BasicFileInfo'); y = adiff.graw(b, 'BasicFileInfo')
    y = y.replace('_after'.encode('utf-16le'), '_base'.encode('utf-16le'))
    new = []
    for m in GUID.finditer(y):
        if m.group(0).decode('utf-16le') not in new: new.append(m.group(0).decode('utf-16le'))
    p, old = bfi_next(x, new)
    df = [i for i in range(len(y)) if p[i] != y[i]]
    print('EXACT' if not df else 'MISMATCH', len(p), len(y), df[:10])
