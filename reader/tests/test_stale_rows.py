"""rvt_entities.stale_rows: ElemTable ids with no occurrence in Partitions. 2024 Autodesk Snowdon Structural sample: exactly 20 (c3x-rvtread items 38-42, first 665535);
2024 Construction .rte: 0. Run: python3 tests/test_stale_rows.py"""
import os, sys
here = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, here)
import rvt_entities as R
a = os.path.join(here, 'corpus/2024/43_Snowdon_Towers_Sample_Structural.rvt'); b = os.path.join(here, 'corpus/2024/71_Construction-DefaultMetric.rte')
if not (os.path.exists(a) and os.path.exists(b)): print('SKIP no corpus'); sys.exit(0)
ra = R.stale_rows(a); assert len(ra) == 20 and ra[0] == 665535, ra
assert R.stale_rows(b) == []
print('PASS', len(ra))
