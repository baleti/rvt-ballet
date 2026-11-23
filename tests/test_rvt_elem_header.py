"""Synthetic tests for tools/rvt_elem_header.py (no sample data)."""
import os, struct, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
import pytest
import rvt_elem_header as H


def _hdr(eid, entries, tail=b'\x00' * 40, tag=0x05e5):
    body = H.build_entries(entries)
    return struct.pack('<QIHI', eid, 18 + len(body) + len(tail), tag, len(entries)) + body + tail


def P(pid, ep):          # parameter entry (kind 4), 2026 form
    return (pid, -1, 4, ep)


def test_roundtrip():
    ents = [P(-1002052, 1083), P(-1001105, 1083), P(-1001007, 1083)]
    h = H.parse(_hdr(1384721, ents))
    assert h['id'] == 1384721 and h['tag'] == 0x05e5
    assert h['entries'] == ents
    assert h['end'] == 18 + 22 * 3


def test_known_entry_bytes_2026_parameter():
    # one entry as seen in a Revit 2026 file: Family and Type (-1002052) set in episode 1083
    raw = bytes.fromhex('bcb5f0ffffffffff' 'ffffffffffffffff' '0400' '3b040000')
    assert H.build_entries([P(-1002052, 1083)]) == raw


def test_known_entry_bytes_2024_kinds():
    # entries as seen in a Revit 2024 header: whole element (kind 1) and sub-object 1 (kind 3)
    raw = bytes.fromhex('ffffffffffffffff' 'ffffffffffffffff' '0100' 'ba030000'
                        'ffffffffffffffff' '0100000000000000' '0300' 'a8030000')
    h = H.parse(struct.pack('<QIHI', 7, 62, 0x059f, 2) + raw)
    assert h['entries'] == [(-1, -1, 1, 954), (-1, 1, 3, 936)]


def test_diff_reports_template_copy():
    revit = H.parse(_hdr(1, [P(-1002052, 1083), P(-1001007, 1083)]))
    copied = H.parse(_hdr(1, [P(-1002052, 1082), P(-1001122, 1082)]))
    only_a, only_b, ep = H.diff(revit, copied)
    assert only_a == [(-1001007, -1, 4)] and only_b == [(-1001122, -1, 4)] and ep == [(-1002052, -1, 4)]


def test_rejects_truncation_and_implausible_count():
    good = _hdr(5, [P(-1002052, 7)])
    with pytest.raises(ValueError):
        H.parse(good[:20])
    bad = bytearray(good); struct.pack_into('<I', bad, 14, 100000)
    with pytest.raises(ValueError):
        H.parse(bytes(bad))
