"""c2x-opusadds q91: genlib2.rep_many must refuse to substitute the invalid-id sentinel (-1, all ones) or 0: add_tag once mapped 4294967295 on a
4-byte-id file and rewrote all -1 slots of the new tag (Revit 2023 silently dropped it). Synthetic bytes, no model needed."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'write-lab'))
import genlib2
buf = (5).to_bytes(4, 'little') + b'\xff' * 4 + (7).to_bytes(4, 'little')
assert bytes(genlib2.rep_many(buf, {5: 9}, 4)) == (9).to_bytes(4, 'little') + b'\xff' * 4 + (7).to_bytes(4, 'little')
for bad, W in ((2**32 - 1, 4), (2**64 - 1, 8), (0, 4)):
    try: genlib2.rep_many(buf, {bad: 9}, W); print('FAIL: sentinel %d accepted' % bad); sys.exit(1)
    except ValueError: pass
print('PASS')
