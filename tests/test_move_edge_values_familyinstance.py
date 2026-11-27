#!/usr/bin/env python3
"""FamilyInstance move edge values (2024 synthetic cols2 template, column 301563): nan/inf/huge refused at validate, zero/-0.0 refused, below 1e-6 ft refused (never a silent no-op or a garbage write). Skips when the local scene is absent."""
import os, sys
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
P = os.path.expanduser(os.environ.get('COLS2', '~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte'))
if not os.path.exists(P): print('SKIP: scene absent'); sys.exit(0)
from rvtballet import edit
buf = open(P, 'rb').read()
for dx in (float('nan'), float('inf'), -float('inf'), 1e300, 1e12, -1e12, 0.0, -0.0, 1e-12, 5e-324):
    try: edit.apply_full(buf, [edit.validate_op({'op': 'move', 'eid': 301563, 'dx': dx, 'dy': 0.0, 'dz': 0.0})]); sys.exit('FAIL: accepted dx=%r' % dx)
    except edit.EditError: pass
print('PASS')
