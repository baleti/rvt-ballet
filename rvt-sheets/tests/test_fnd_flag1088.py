"""pile cap family lines flagged 0x1088004 (no 0x200 bit) are not drawn in plans: the cross lines through the piles of 'M_Pile Cap-4 Pile'
are absent from Revit's rst_advanced S-1.0 (2020 and 2023 P +.025, R unchanged; Snowdon S100 / rst_basic S101 neutral)"""
import os, sys, inspect
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets import viewdraw


def test_rule_present_and_switchable():
    src = inspect.getsource(viewdraw.ViewDrawer._draw)
    i = src.index("foundation_1088_lines_skipped")
    blk = src[src.rindex('if cid == -2001300', 0, i):i]
    assert "0x1088004" in blk and "v['kind'] == 'plan'" in blk and "RVT_FND_FLAG1088" in blk and "'FamilyInstance'" in blk
