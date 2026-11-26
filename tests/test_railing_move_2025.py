#!/usr/bin/env python3
"""Railing move (Revit 2025, fresh API-made railing 1032734, c2x-rvtmove 2026-11-26): refused by default; with RVTBALLET_ENABLE_RAILMOVE=1 the railing, sketch, path and rail child records translate +dx like the Revit twin mvrl25.
Needs local scene ~/c2x-diff/cwrl25/after.rvt (Snowdon 2025 sample + API railing); skips when absent. Env RAIL_OUT=path keeps the output."""
import os, sys
P = os.path.expanduser(os.environ.get('RAIL_SCENE', '~/c2x-diff/cwrl25/after.rvt'))
if not os.path.exists(P): print('SKIP: scene absent'); sys.exit(0)
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtballet import edit, save
buf = open(P, 'rb').read(); op = edit.validate_op({'op': 'move', 'eid': int(os.environ.get('RAIL_EID', '1032734')), 'dx': 1.0, 'dy': 0, 'dz': 0})
os.environ.pop('RVTBALLET_ENABLE_RAILMOVE', None)
try: edit.apply_full(buf, [op]); sys.exit('FAIL: accepted without opt-in')
except edit.EditError: pass
os.environ['RVTBALLET_ENABLE_RAILMOVE'] = '1'
out = edit.apply_full(buf, [op])[0]
if os.environ.get('RAIL_OUT'): open(os.environ['RAIL_OUT'], 'wb').write(out)
save._readback(buf, out, [op])
print('OK: refused by default; accepted with opt-in')
