"""ESCAPE regression (c6x-rvtwrite 210): flipping bit 0 of a FAT entry for a sector BEYOND the end of the file (free 0xFFFFFFFF -> 0xFFFFFFFE) was ACCEPTED by the save gate (2024 .rte, second FAT sector). Must be refused; untouched files must still pass."""
import os, sys, struct, glob
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtballet import save
fs = [f for f in sorted(glob.glob(os.path.expanduser('~/c3x-codexlab-oracle/*.rte')) + glob.glob(os.path.expanduser('~/rvt-research/write-lab/scenes/*.rte')))][:60]
if not fs: print('skip: no sample'); sys.exit(0)
args = lambda x: (bytes(x), 1 << struct.unpack_from('<H', x, 30)[0], len(x) // (1 << struct.unpack_from('<H', x, 30)[0]), struct.unpack_from('<I', x, 44)[0], 0, struct.unpack_from('<I', x, 72)[0])
flipped = ok = 0
for f in fs:
    b = bytearray(open(f, 'rb').read())
    if b[:8] != bytes.fromhex('d0cf11e0a1b11ae1'): continue
    ssz = args(b)[1]; nfat = args(b)[3]; per = ssz // 4; nds = (len(b) - ssz + ssz - 1) // ssz
    assert not save._cfb_structure_bad(*args(b)), 'untouched file flagged: ' + f
    ok += 1
    if nds >= nfat * per: continue      # no free FAT tail entry to flip
    fat1 = struct.unpack_from('<I', b, 76 + 4 * (nds // per))[0]; o = (fat1 + 1) * ssz + 4 * (nds % per)
    assert struct.unpack_from('<I', b, o)[0] == 0xFFFFFFFF, 'tail entry not free in the original'
    b[o] ^= 1
    assert save._cfb_structure_bad(*args(b)), 'tail FAT entry flip accepted: ' + f
    flipped += 1
print('OK', ok, 'untouched files pass,', flipped, 'tail-entry flips refused')
