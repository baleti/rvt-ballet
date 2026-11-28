"""tools/ink_attrib.py: id colours survive the PDF writer's colour rounding (decode tolerates +-1 per channel), whites are kept white
(background / masking fills draw no ink), and every drawn prim of an SVG gets its own code"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import ink_attrib as I


def _rgb(h): return [int(h[i:i + 2], 16) for i in (1, 3, 5)]


def test_codes_roundtrip_with_rounding():
    ks = [1, 2, 63, 64, 4095, 4096, 99999, (1 << 18) - 3]
    for d in (-1, 0, 1):
        a = np.array([[[c + d for c in _rgb(I.enc(k))] for k in ks]])
        assert I.dec_lab(a).tolist() == [ks]
    assert I.dec_lab(np.array([[[255, 255, 255]]]))[0, 0] == 0


def test_recolour():
    svg = ('<svg width="10mm" height="10mm" viewBox="0 0 10 10"><rect width="100%" height="100%" fill="#fff"/>'
           '<g data-view="7"><path d="M0 0 L1 1" fill="none" stroke="#123456" data-e="5"/><path d="M0 0 L1 0 L1 1 Z" fill="#ff0000" stroke="none"/>'
           '<text fill="#000" data-e="5">a</text><image x="0" y="0" width="2" height="2" href="data:,"/></g></svg>')
    s, codes = I.recolour(svg)
    assert 'fill="#ffffff"' in s and '#123456' not in s and '#ff0000' not in s and '<image' not in s
    assert sorted(codes.values(), key=str) == sorted([(5, 7, 'e'), (None, 7, 'fill'), (None, 7, 'image')], key=str)
