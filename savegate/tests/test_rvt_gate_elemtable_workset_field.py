"""c6x-rvtread 2026-11-18: in a workshared 2024+ file the ElemTable +36 field holds the workset number; the rule 'zero in every genuine row' flagged a file Revit 2024 itself wrote (SaveAs of a worksets scene). Untouched must pass; a damaged high half (+38) must still be refused. Local scene file only."""
import os, sys, struct, zlib, tempfile, pytest
from savegate.adapters import RvtAdapter
WL = os.path.expanduser('~/rvt-research/write-lab')
F = os.path.expanduser('~/rvt-research/vg-scenes/2024_vg_worksets.rvt')
pytestmark = pytest.mark.skipif(not os.path.exists(F), reason='scene absent (local only)')

def _out(off_in_row):
    sys.path.insert(0, WL); import cfb, rvtw, olefile
    b = open(F, 'rb').read()
    st = rvtw.Stream(cfb.CFB(b).streams()['Global/ElemTable'].data); P = bytes(st.payload); i = P.find(rvtw.GZ)
    a = zlib.decompressobj(-15).decompress(P[i + 10:])
    do = zlib.decompressobj(-15); do.decompress(P[i + 10:]); dl = len(P) - i - 10 - len(do.unused_data)
    for row in range(5, 200):      # a damaged byte whose deflate can be padded to the exact original size
        a2 = bytearray(a)
        if off_in_row is not None: a2[6 + 40 * row + off_in_row] = 0xEE
        a2 = bytes(a2)
        try: z = rvtw.deflate_to_size(a2, dl); break
        except ValueError:
            if off_in_row is None: pytest.skip('untouched stream cannot be re-deflated to size')
    else: pytest.skip('no exact-size deflate found')
    gz = P[i:i + 10] + z + struct.pack('<II', zlib.crc32(a2) & 0xffffffff, len(a2)) + do.unused_data[8:]
    new = st.build(P[:i] + gz)
    p = tempfile.mktemp(suffix='.rvt'); open(p, 'wb').write(b)
    o = olefile.OleFileIO(p, write_mode=True); assert len(new) == len(o.openstream('Global/ElemTable').read()); o.write_stream('Global/ElemTable', new); o.close()
    out = open(p, 'rb').read(); os.unlink(p); return out

def test_untouched_worksets_file_passes(): assert RvtAdapter().source_damage(open(F, 'rb').read()) == []
def test_untouched_roundtrip_passes(): assert RvtAdapter().source_damage(_out(None)) == []
def test_workset_high_half_damage_refused(): assert any('ElemTable' in x for x in RvtAdapter().source_damage(_out(38)))
def test_zero_field_damage_refused(): assert any('ElemTable' in x for x in RvtAdapter().source_damage(_out(24)))
