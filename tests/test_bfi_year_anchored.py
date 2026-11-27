"""The Revit year of a file comes from BasicFileInfo anchored on 'Autodesk Revit NNNN' / 'Format: NNNN' (save._bfi_year/_buf_year,
edit._src_year), never from the first bare 20xx: a central-model path like C:\\Jobs\\2026\\ or a build string comes first in real files.
Synthetic strings; plus parity with segedit.file_version on the local Autodesk corpus when present. (c2x-opusmoves 2026-11-27)"""
import os, sys, glob
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, R); sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab'))
from rvtballet import save, edit, segedit
assert save._bfi_year('Worksharing: Not enabled\r\nCentral Model Path: C:\\Jobs\\2026\\a.rvt\r\nFormat: 2023\r\nBuild: 20220311_1515(x64)') == '2023'
assert save._bfi_year('Central Model Path: D:\\2021\\x.rvt') is None
assert save._bfi_year('Autodesk Revit 2022 (Build: 22.0)') == '2022'
bad = [f for f in sorted(glob.glob(os.path.expanduser('~/rvt-research/corpus/20*/*.r[tv][et]')))
       if save._buf_year(open(f, 'rb').read()) != segedit.file_version(f) or edit._src_year(f) != int(segedit.file_version(f))]
if bad: print('FAIL', bad[:5]); sys.exit(1)
print('OK anchored year (synthetic + corpus parity)')
