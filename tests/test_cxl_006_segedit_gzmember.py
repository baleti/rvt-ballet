"""Exercise the segment writer using in-memory partition payloads."""
import gzip
import random
import struct
import sys
from types import SimpleNamespace
import zlib

import pytest

from rvtballet import segedit


HEADER = bytes.fromhex('1f8b080000000000000b')
HS = 16


def gzip_member(raw, level=9, header=HEADER):
    compressor = zlib.compressobj(level, wbits=-15)
    body = compressor.compress(raw) + compressor.flush()
    return header + body + struct.pack('<II', zlib.crc32(raw), len(raw))


@pytest.fixture
def writer_boundaries(monkeypatch):
    # The source-only checkout lacks the write-lab encoder and page ECC.
    # Supply only those boundaries. Segedit still builds and applies patches.
    def encode(raw, header, body_size):
        compressed = gzip_member(raw, header=header)
        if body_size is None or len(compressed) - 18 == body_size:
            return compressed
        stored = gzip_member(raw, level=0, header=header)
        if len(stored) - 18 == body_size:
            return stored
        raise ValueError('no exact encoding in the fixture')

    monkeypatch.setattr(segedit, '_paths', lambda: None)
    monkeypatch.setitem(sys.modules, 'rvtw', SimpleNamespace(gz_member=encode))
    monkeypatch.setitem(sys.modules, 'ecc', SimpleNamespace(parity=lambda data, size: data))


class MemoryPart(segedit.SegPart):
    def __init__(self, data):
        self.data = data
        self.name = 'synthetic partition'
        self.plen = len(data)
        self._walk()

    def payload(self, start, size):
        assert start >= 0
        return self.data[start:start + size]

    def npages(self):
        return (self.plen + segedit.PAGE_PAYLOAD - 1) // segedit.PAGE_PAYLOAD

    def page_cap(self, index):
        return min(segedit.PAGE_PAYLOAD, self.plen - index * segedit.PAGE_PAYLOAD)

    page_len = page_cap

    def encoded(self, index):
        start, end, _, _ = self.mem[index]
        return self.data[start:end]


def partition(rng, members, slack=512):
    """Frame (encoded member, raw size, record count) triples."""
    data = bytearray(rng.randbytes(20))
    for encoded, size, count in members:
        stored_len = len(encoded) + 8
        data += rng.randbytes(4)
        data += struct.pack('<III', count, stored_len, size - HS * count)
        data += rng.randbytes(8)
        data += encoded
        data += rng.randbytes(2) + struct.pack('<I', stored_len) + rng.randbytes(2)
    # A raw interlude after the final footer terminates the member run.
    return MemoryPart(bytes(data) + b'\x00' + rng.randbytes(19) + bytes(slack))


def session(part):
    edit = segedit.Session.__new__(segedit.Session)
    edit.ctx = SimpleNamespace(hs=HS, W=4)
    edit.sp = part
    edit.J = segedit.Joined(part)
    edit.edits = []
    edit.touched = set()
    edit._year = 2026
    edit._legacy_check()
    return edit


def splice(edit, mode):
    patches, delta, _ = edit.build(mode)
    original = edit.sp
    out = bytearray(original.data)
    if patches:
        for index, data in edit.new_stream_pages(patches, delta):
            start = index * segedit.PAGE_PAYLOAD
            assert len(data) == original.page_cap(index)
            out[start:start + len(data)] = data
    return MemoryPart(bytes(out))


def pack_records(records):
    """Encode synthetic long records from (four-byte ID, body) pairs."""
    previous = 0
    parts = []
    for record_id, body in records:
        parts.append(struct.pack('<I4sII', previous, record_id, zlib.adler32(body),
                                 len(body)) + body)
        previous = len(body)
    # The first record's preceding A field is outside this member.
    return b''.join(parts)[4:] + struct.pack('<I', previous)


def set_body(edit, index, records, record_index, body, modify):
    start = edit.sp.offs[index] - 4 + sum(HS + len(old) for _, old in records[:record_index])
    old_body = records[record_index][1]
    end = start + HS + len(old_body)
    if modify:
        edit._modify(start, end, {'short': False}, [(start + HS, len(old_body), body)])
    else:
        assert len(old_body) == len(body)
        edit._replace(start + 8, 4, struct.pack('<I', zlib.adler32(body)))
        edit._replace(start + HS, len(old_body), body)


@pytest.mark.parametrize('seed', range(6000, 6240))
def test_random_member_splices(seed, writer_boundaries):
    rng = random.Random(seed)
    mode = 'fit' if seed % 3 == 0 else 'shift'
    originals = [[(rng.randbytes(4), rng.randbytes(rng.randint(1, 180)))
                  for _ in range(rng.randint(2, 5))]
                 for _ in range(rng.randint(3, 7))]
    originals.extend([None, None])
    rng.shuffle(originals)
    special = iter([b'', rng.randbytes(1)])
    raws = [pack_records(records) if records is not None else next(special)
            for records in originals]
    levels = [0 if mode == 'fit' or index % 2 == 0 else 9 for index in range(len(raws))]
    members = [(gzip_member(raw, level), len(raw), len(records or []))
               for raw, level, records in zip(raws, levels, originals)]
    before = partition(rng, members)
    assert [before.encoded(k) for k in range(len(before.mem))] == [m[0] for m in members]

    candidates = [k for k, records in enumerate(originals) if records is not None]
    dirty = rng.sample(candidates, rng.randint(1, len(candidates) - 1))
    expected_records = originals.copy()
    expected_raws = raws.copy()
    changes = []
    edit = session(before)
    for k in dirty:
        records = originals[k]
        j = rng.randrange(1, len(records))
        record_id, old = records[j]
        modify = seed % 2 == 0
        size = rng.randint(0, 225) if modify and mode == 'shift' else len(old)
        body = rng.randbytes(size)
        if body == old:
            body = bytes([old[0] ^ 1]) + old[1:]
        set_body(edit, k, records, j, body, modify)
        changes.append((k, j, body, modify))
        updated = records.copy()
        updated[j] = (record_id, body)
        expected_records[k] = updated
        expected_raws[k] = pack_records(updated)

    assert edit.dirty_raws() == {k: expected_raws[k] for k in dirty}
    after = splice(edit, mode)
    assert len(after.mem) == len(members)
    assert gzip.decompress(b''.join(after.encoded(k) for k in range(len(members)))) == (
        b''.join(expected_raws)
    )
    shift = 0
    raw_offset = 0
    for k, (start, end, _, _) in enumerate(before.mem):
        new_start, new_end, new_size, new_stored = after.mem[k]
        assert new_start == start + shift
        assert after.offs[k] == raw_offset
        assert new_size == len(expected_raws[k])
        assert new_stored == new_end - new_start + 8
        _, frame = after.frame_before(k)
        count = len(expected_records[k] or [])
        assert struct.unpack_from('<III', frame, 24 if k == 0 else 12) == (
            count, new_stored, new_size - HS * count
        )
        assert gzip.decompress(after.encoded(k)) == expected_raws[k]
        if k not in dirty:
            assert after.encoded(k) == before.encoded(k)
        shift += (new_end - new_start) - (end - start)
        raw_offset += new_size
        assert new_end == end + shift
        if mode == 'fit':
            assert (new_start, new_end) == (start, end)
    assert after.jlen == raw_offset
    assert len(after.data) == len(before.data)
    tail_start = before.mem[-1][1] + 8
    assert after.data[tail_start + shift:tail_start + shift + 20] == (
        before.data[tail_start:tail_start + 20]
    )

    repeat = session(after)
    for k, j, body, modify in changes:
        set_body(repeat, k, expected_records[k], j, body, modify)
    assert splice(repeat, mode).data == after.data


@pytest.mark.parametrize('mutation', ['garbage', 'crc', 'isize', 'truncated-deflate'])
def test_edit_refuses_mutated_member(mutation, writer_boundaries):
    rng = random.Random(6240)
    raw = rng.randbytes(80)
    encoded = gzip_member(raw, level=0)
    if mutation == 'garbage':
        # Extra bytes inside the frame, after DEFLATE and before the valid trailer.
        encoded = encoded[:-8] + rng.randbytes(7) + encoded[-8:]
    elif mutation == 'crc':
        encoded = encoded[:-8] + bytes([encoded[-8] ^ 1]) + encoded[-7:]
    elif mutation == 'isize':
        encoded = encoded[:-4] + bytes([encoded[-4] ^ 1]) + encoded[-3:]
    else:
        encoded = encoded[:-9] + encoded[-8:]
    part = partition(rng, [(gzip_member(b''), 0, 0), (encoded, len(raw), 0),
                           (gzip_member(raw[:1]), 1, 0)])
    edit = session(part)
    edit._replace(0, 1, rng.randbytes(1))
    with pytest.raises(segedit.Refused, match='member 1 .* damaged'):
        edit.build('shift')


@pytest.mark.parametrize('new_size', [131071, 131072])
def test_member_growth_limit(new_size, writer_boundaries):
    rng = random.Random(6241)
    records = [(rng.randbytes(4), rng.randbytes(8)) for _ in range(2)]
    raw = pack_records(records)
    part = partition(rng, [(gzip_member(raw), len(raw), 2)], slack=200000)
    edit = session(part)
    body = rng.randbytes(new_size - 2 * HS - len(records[0][1]))
    set_body(edit, 0, records, 1, body, modify=True)
    if new_size == 131072:
        with pytest.raises(segedit.Refused, match='exceed the member size limit'):
            edit.build('shift')
    else:
        after = splice(edit, 'shift')
        assert after.member_raw(0) == pack_records([records[0], (records[1][0], body)])
        assert len(after.data) == len(part.data)


def test_cross_member_replacement_is_refused(writer_boundaries):
    rng = random.Random(6242)
    raws = [rng.randbytes(10), b'', rng.randbytes(10)]
    part = partition(rng, [(gzip_member(raw), len(raw), 0) for raw in raws])
    edit = session(part)
    edit._replace(9, 2, rng.randbytes(2))
    with pytest.raises(segedit.Refused, match='crosses the boundary'):
        edit.build('shift')


def test_shift_growth_without_padding_is_refused(writer_boundaries):
    rng = random.Random(6243)
    raw = rng.randbytes(1) * 128
    tail = rng.randbytes(256)
    part = partition(rng, [(gzip_member(raw), len(raw), 0),
                           (gzip_member(tail), len(tail), 0)], slack=0)
    edit = session(part)
    edit._replace(0, len(raw), rng.randbytes(len(raw)))
    patches, delta, _ = edit.build('shift')
    assert delta > 0
    with pytest.raises(segedit.Refused, match='no zero pad to consume'):
        list(edit.new_stream_pages(patches, delta))


@pytest.mark.xfail(strict=True, raises=IndexError,
                   reason='new_stream_pages indexes empty patches after a fit no-op')
def test_repeated_fit_edit_can_generate_pages(writer_boundaries):
    rng = random.Random(6244)
    records = [(rng.randbytes(4), rng.randbytes(8)) for _ in range(2)]
    raw = pack_records(records)
    before = partition(rng, [(gzip_member(raw, level=0), len(raw), 2)])
    body = rng.randbytes(8)
    assert body != records[1][1]
    first = session(before)
    set_body(first, 0, records, 1, body, modify=True)
    after = splice(first, 'fit')

    repeat = session(after)
    set_body(repeat, 0, [records[0], (records[1][0], body)], 1, body, modify=True)
    patches, delta, _ = repeat.build('fit')
    assert patches == []
    assert delta == 0
    assert list(repeat.new_stream_pages(patches, delta)) == []
