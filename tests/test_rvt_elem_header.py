"""Synthetic tests for tools/rvt_elem_header.py (no sample data)."""
import os, struct, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
import pytest
import rvt_elem_header as H


def _hdr(eid, entries, tail=b'\x00' * 40, tag=0x05e5):
    body = H.build_entries(entries)
    return struct.pack('<QIHI', eid, 18 + len(body) + len(tail), tag, len(entries)) + body + tail


def test_roundtrip_sorted():
    ents = [(-1001007, 1083), (-1002052, 1083), (-1001105, 1083)]
    h = H.parse(_hdr(1384721, ents))
    assert h['id'] == 1384721 and h['tag'] == 0x05e5
    assert h['entries'] == sorted(ents)
    assert h['end'] == 18 + 22 * 3


def test_known_entry_bytes():
    # one entry as seen in a Revit 2026 file: Family and Type (-1002052) set in episode 1083
    raw = bytes.fromhex('bcb5f0ffffffffff' 'ffffffffffffffff' '0400' '3b040000')
    assert H.build_entries([(-1002052, 1083)]) == raw


def test_diff_reports_template_copy():
    revit = H.parse(_hdr(1, [(-1002052, 1083), (-1001007, 1083)]))
    copied = H.parse(_hdr(1, [(-1002052, 1082), (-1001122, 1082)]))
    only_a, only_b, ep = H.diff(revit, copied)
    assert only_a == [-1001007] and only_b == [-1001122] and ep == [-1002052]


def test_rejects_bad_filler_and_truncation():
    good = _hdr(5, [(-1002052, 7)])
    bad = bytearray(good); bad[18 + 9] = 0
    with pytest.raises(ValueError):
        H.parse(bytes(bad))
    with pytest.raises(ValueError):
        H.parse(good[:20])
