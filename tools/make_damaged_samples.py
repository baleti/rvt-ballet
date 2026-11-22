#!/usr/bin/env python3
"""make_damaged_samples.py SAMPLE.rvt OUTDIR YEAR  (c3x-opusjudge): writes the damaged-file regression set for the batch judge plus MANIFEST.tsv.
Files: good_ctl, zero, trunc_half, trunc_tail4k, flip_mid, good_ctl_after. Measured on Revit 2024 (hvac sample): zero -> COleException 0x80004005, trunc_half -> 0x80030109,
trunc_tail4k -> CArchiveException 105, flip_mid -> OPENS (screen PASS, silent damage), controls PASS. Use an Autodesk sample only. Then:
  python3 tools/rvt_batch_judge.py OUTDIR/MANIFEST.tsv"""
import os, sys
src, out, year = sys.argv[1], os.path.abspath(sys.argv[2]), sys.argv[3]
s = open(src, 'rb').read(); os.makedirs(out, exist_ok=True)
b = bytearray(s); b[len(s) // 3] ^= 0xFF
ext = os.path.splitext(src)[1].lower() or '.rvt'      # keep the document kind: a template named .rvt is refused by Revit as the wrong file type (2022/2025 rows 2026-11-22)
files = {'good_ctl': s, 'zero': b'', 'trunc_half': s[:len(s) // 2], 'trunc_tail4k': s[:-4096], 'flip_mid': bytes(b)}
for n, d in files.items(): open(os.path.join(out, n + ext), 'wb').write(d)
order = ['good_ctl', 'zero', 'trunc_half', 'trunc_tail4k', 'flip_mid', 'good_ctl']
open(os.path.join(out, 'MANIFEST.tsv'), 'w').write(''.join('%s\t%s\tdmg_%s%s\n' % (year, os.path.join(out, n + ext), n, '_after' if i == 5 else '') for i, n in enumerate(order)))
print('wrote', len(files), 'files and MANIFEST.tsv in', out)
