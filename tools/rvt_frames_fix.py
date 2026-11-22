#!/usr/bin/env python3
"""rvt_frames_fix.py IN.rvt OUT.rvt: rewrite ONLY the frame fields f2 (piece code), f3 (X1), f5 (X2) that rvt_frames_regen's payload-derived model disagrees with, in every record-bearing Partitions
stream; member bytes, f0/f1/f4/f6/f7, tiny non-record partitions are not touched. Prints each patched frame. (c5x-opusdiag 2026-11-22; lab tool, judge the result in the Revit VM.)"""
import sys, os, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
WL = os.path.expanduser('~/rvt-research/write-lab'); sys.path.insert(0, WL); os.environ.setdefault('EXACT', '1'); os.environ.setdefault('KEEPREST', '1')
import wledit, rvt_frames_regen as R, cfb, rvtw
src, dst = sys.argv[1], sys.argv[2]
ed = wledit.Editor(src); S = cfb.CFB(open(src, 'rb').read()).streams(); W = R.id_width(S); n = 0
for pn in [x for x in S if x.startswith('Partitions/')]:
    pt = ed.part(pn)
    if pt.n <= 3: continue
    exp = R.regen(pt, W)
    for k, (code, x1, x2) in sorted(exp.items()):
        g = pt.gaps[k]; u = struct.unpack_from('<8I', bytes(g))
        if (u[2], u[3], u[5]) != (code, x1, x2):
            print('patch %s gap %d: code/X1/X2 %s -> %s' % (pn, k, (u[2], u[3], u[5]), (code, x1, x2))); struct.pack_into('<II', g, 8, code, x1); struct.pack_into('<I', g, 20, x2); pt.mem[k + 1]['f1'] = code; n += 1      # the editor re-tags piece codes from the member's carried f1 on save

print('patched frames:', n)
ed.save(dst)
