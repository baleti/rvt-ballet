"""ESCAPE regression (c6x-rvtwrite 183): flipping bit 0 of the CFB root entry size (mini stream size 10240 -> 10241, not a multiple of the 64-byte mini sector) was ACCEPTED by the save gate on 2025/2026 scenes. Must be refused; the untouched file passes the structure check. Skips without the sample."""
import os, sys, struct, glob
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtballet import save
cands = [os.path.expanduser(p) for p in ('~/demo-state/c3x-codexlab-oracle/2025_original.rte', '~/rvt-research/write-lab/scenes/2026_writer_topo1.rte')]
fs = [f for f in cands if os.path.exists(f)]
if not fs: print('skip: no sample'); sys.exit(0)
for f in fs:
    b = bytearray(open(f, 'rb').read()); ssz = 1 << struct.unpack_from('<H', b, 30)[0]; o = (struct.unpack_from('<I', b, 48)[0] + 1) * ssz + 0x78
    args = lambda x: (bytes(x), ssz, len(x) // ssz, struct.unpack_from('<I', x, 44)[0], 0, struct.unpack_from('<I', x, 72)[0])
    assert not save._cfb_structure_bad(*args(b)), 'untouched file flagged'
    b[o] ^= 1
    assert save._cfb_structure_bad(*args(b)), 'odd root size accepted: ' + f
print('OK root size not multiple of 64 refused on', len(fs), 'files')
