#!/usr/bin/env python3
"""Curtain wall move (Revit 2025, fresh 1-panel curtain wall, c2x-rvtmove 2026-11-26): refused by default; with RVTBALLET_ENABLE_CURTAINMOVE=1 + WALL_COMOVE=1 only the wall record and its panel Trf change, +dx exactly.
Needs the local scene ~/c2x-diff/cwrl25/after.rvt (Autodesk Snowdon 2025 sample + API-made curtain wall 1032722, rvt_diff_vm op addcurtain); skips when absent. Revit VM verdict: judge1 PASS."""
import os, sys, struct
P = os.path.expanduser(os.environ.get('CW_SCENE', '~/c2x-diff/cwrl25/after.rvt'))
if not os.path.exists(P): print('SKIP: scene absent'); sys.exit(0)
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtballet import edit
buf = open(P, 'rb').read(); op = edit.validate_op({'op': 'move', 'eid': int(os.environ.get('CW_EID', '1032722')), 'dx': 1.0, 'dy': 0, 'dz': 0})
for k in ('RVTBALLET_ENABLE_CURTAINMOVE', 'RVTBALLET_ENABLE_WALL_COMOVE'): os.environ.pop(k, None)
try: edit.apply_full(buf, [op]); sys.exit('FAIL: accepted without opt-in')
except edit.EditError: pass
os.environ['RVTBALLET_ENABLE_CURTAINMOVE'] = '1'; os.environ['RVTBALLET_ENABLE_WALL_COMOVE'] = '1'
out = edit.apply_full(buf, [op])[0]
from rvtballet import save
save._readback(buf, out, [op])      # product readback: exact +dx on the wall, no other element differs undeclared
print('OK: refused by default; accepted with opt-in')
