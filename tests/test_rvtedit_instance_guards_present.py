"""STATIC presence check (not a behaviour test) of the instance guards added from Revit-made witnesses (c4x-rvtdiff 2026-11-22):
 - move of a line-based instance shifts GLine.m_origin (Facades 2024 976108; Revit VM PASS)
 - move of a face-hosted instance is refused (PointOnFaceDriver; Revit also flips m_zAxis, writer does not)
 - rotate of a line-based instance is refused (Revit leaves it unrotated)
The behaviour tests need a 4 GB model load (tests/test_move_gline_instance.py covers the first one). Skipped when the lab file is absent."""
import os, sys
P = os.path.expanduser('~/rvt-research/edit-lab/rvtedit.py')
if not os.path.exists(P):
    print('skip: rvtedit.py absent'); sys.exit(0)
s = open(P).read()
for needle in ("RVTEDIT_MOVE_GLINE", "RVTEDIT_MOVE_FACEHOSTED", "PointOnFaceDriver.m_xyz", "RVTEDIT_ROTATE_LINEBASED"):
    assert needle in s, 'guard missing from rvtedit.py: ' + needle
print('instance guards present (static check only)')
