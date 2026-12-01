"""2023 rotate is allowed ONLY behind RVTBALLET_PRE2024_OPS=1 (3 Autodesk files judge1-green: Arch_Link column, Technical_school planting, rme_basic column);
2020-2022 stay without rotate and no year has rotate in a default-on table. Pure table check, no file needed."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtballet import save
assert 'rotate' in save.PRE2024_OPS['2023']
for y in ('2020', '2021', '2022'): assert 'rotate' not in save.PRE2024_OPS[y], y
for t in (save.PRE2024_DEFAULT_SAVEAS, save.PRE2024_DEFAULT_OVERWRITE):
    for y, ops in t.items(): assert 'rotate' not in ops, (y, ops)
print('PASS')
