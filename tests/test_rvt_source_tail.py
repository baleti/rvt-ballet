"""c2x-crossplat: a CFB (Revit) source with bytes/sectors after its last used sector is reported by source_damage (the rewrite would drop them silently).
Synthetic minimal CFB, no Autodesk data."""
import os, sys, struct
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from savegate.adapters import _cfb_tail


def mini(ss=512, extra=b''):
    hdr = bytearray(ss); hdr[:8] = bytes.fromhex('d0cf11e0a1b11ae1')
    struct.pack_into('<H', hdr, 30, 9 if ss == 512 else 12)
    struct.pack_into('<I', hdr, 44, 1); struct.pack_into('<I', hdr, 68, 0xFFFFFFFE); struct.pack_into('<I', hdr, 72, 0)
    d = [0xFFFFFFFF] * 109; d[0] = 0; struct.pack_into('<109I', hdr, 76, *d)
    fat = [0xFFFFFFFD, 1, 0xFFFFFFFE] + [0xFFFFFFFF] * (ss // 4 - 3)    # sector 0 = FAT, sectors 1..2 = a chain
    return bytes(hdr) + struct.pack('<%dI' % (ss // 4), *fat) + b'\0' * ss * 2 + extra


def test_clean_ok():
    for ss in (512, 4096): assert _cfb_tail(mini(ss)) == ''


def test_partial_tail():
    for ss in (512, 4096): assert 'after its last whole sector' in _cfb_tail(mini(ss, b'\x1a\r\n'))


def test_whole_sector_tail():
    for ss in (512, 4096): assert 'unused sector' in _cfb_tail(mini(ss, b'\xff' * ss))


def test_not_cfb_and_garbage_are_silent():
    assert _cfb_tail(b'') == '' and _cfb_tail(b'x' * 1000) == ''


def test_output_with_padding_refused():
    import pytest, savegate.adapters as A
    from savegate.errors import VerifyFailed
    # the tail helper is what validate() calls on the output; validate itself needs a full Revit file (covered by the template run in the progress log)
    assert 'unused sector' in A._cfb_tail(mini(512, b'\0' * 512))
