#!/usr/bin/env python3
"""rvt_hide_link_in_view.py IN.rvt OUT.rvt VIEW_ID LINKINST_ID : LAB/EXPERIMENT (c6x-opusfams 2026-12-03, item 103). Hide a Revit link instance in one view
the way Revit does (Revit 2022 twin of_hidelk22d: the ONLY change is the view record's RvtLinkOverrides.m_invisibleSet gaining the instance id; no global
stream changes are needed for Revit to open it, see the judge). Refuses unless the view record holds exactly one m_invisibleSet field of the layout
(u32 count, count ids, ascending) and the instance id is not in it yet. Writes OUT only (never IN). Autodesk samples / synthetic only; not a product path."""
import os, sys, struct, zlib
for p in ('~/rvt-research/write-lab', '~/rvt-research/edit-lab', '~/rvt-research'): sys.path.insert(0, os.path.expanduser(p))
import wledit
def main(src, out, vid, lid):
    if os.path.realpath(out) == os.path.realpath(src): sys.exit('REFUSED: output equals the input')
    if os.path.exists(out): sys.exit('REFUSED: output exists')
    ed = wledit.Editor(src); W = ed.m.IDW; hs = 12 + W; F = '<Q' if W == 8 else '<I'
    pn, i, r, log, q = ed.trace(vid); b = ed.m.parts[pn]['joined']
    try: ed.trace(lid)
    except Exception: sys.exit('REFUSED: link instance %d has no record' % lid)
    st = [l for l in log if l[1] == 'RvtLinkOverrides.m_invisibleSet']
    if len(st) != 1: sys.exit('REFUSED: view %d holds %d RvtLinkOverrides.m_invisibleSet fields (need exactly 1)' % (vid, len(st)))
    s, e = st[0][2], st[0][3]; cur = bytes(b[s:e])
    n = struct.unpack_from('<I', cur)[0]
    if len(cur) != 4 + n * W: sys.exit('REFUSED: m_invisibleSet layout (%d bytes for %d ids) not as measured' % (len(cur), n))
    ids = [struct.unpack_from(F, cur, 4 + k * W)[0] for k in range(n)]
    if ids != sorted(ids): sys.exit('REFUSED: m_invisibleSet not ascending')
    if lid in ids: sys.exit('REFUSED: link instance already hidden in this view')
    ids = sorted(ids + [lid]); new = struct.pack('<I', len(ids)) + b''.join(struct.pack(F, x) for x in ids)
    rec = bytes(b[i:s]) + new + bytes(b[e:q])
    rec = bytearray(rec); struct.pack_into('<I', rec, 4 + W + 4, len(rec) - hs); struct.pack_into('<I', rec, 4 + W, __import__('zlib').adler32(bytes(rec[4 + W + 8:])) & 0xffffffff); rec = bytes(rec)      # record length + Adler32 content stamp (rvtgen.stamp rule; Revit's twin record equal)
    pt = ed.part(pn)
    pt.replace(q, 4, struct.pack('<I', len(rec) - hs))
    pt.replace(i, q - i, rec)
    ed.save(out); print('ok: view %d hides link instance %d (%d -> %d ids) -> %s' % (vid, lid, n, len(ids), out))
if __name__ == '__main__':
    if len(sys.argv) != 5: sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]))
