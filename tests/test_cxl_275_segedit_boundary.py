"""Numeric boundaries for the segment writer, using in-memory byte streams."""

import io
import random
import struct
import sys
import zlib
from types import SimpleNamespace

import pytest

from rvtballet import segedit as se


INT32 = 2**31
UINT32 = 2**32
EXTREMES = (0, -1, INT32 - 1, INT32, UINT32 - 1, UINT32, 2**63)


def edges(*limits):
    return sorted(set(EXTREMES).union(
        limit + step for limit in limits for step in (-1, 0, 1)
    ))


def seeded(size, seed=275):
    return random.Random(seed).randbytes(size)


def bug(value, reason, raises=AssertionError):
    return pytest.param(value, marks=pytest.mark.xfail(
        strict=True, reason=reason, raises=raises))


@pytest.fixture(autouse=True)
def isolate_external_paths(monkeypatch):
    monkeypatch.setattr(se, '_paths', lambda: None)
    monkeypatch.setattr(sys, 'path', list(sys.path))


def memory_part(blob):
    part = se.SegPart.__new__(se.SegPart)
    part.name = 'synthetic'
    part.plen = len(blob)
    part.payload = lambda start, count: blob[max(start, 0):max(start + count, 0)]
    return part


def member(raw):
    compressor = zlib.compressobj(wbits=-15)
    return (bytes.fromhex('1f8b080000000000000b')
            + compressor.compress(raw) + compressor.flush()
            + struct.pack('<II', zlib.crc32(raw), len(raw)))


def framed(gzip, start=44, stored=None, footer=None):
    head = bytearray(seeded(start))
    size = len(gzip) + 8 if stored is None else stored
    struct.pack_into('<I', head, start - 16, size)
    tail = bytearray(seeded(8, 276))
    struct.pack_into('<I', tail, 2, size if footer is None else footer)
    return bytes(head) + gzip + bytes(tail)


@pytest.mark.parametrize('start', [23, 24, 25, 43, 44, 45, 4091, 4092, 4093, 4095, 4096, 4097])
def test_member_search_window(start):
    gzip = member(seeded(5))
    part = memory_part(framed(gzip, start))
    if not 24 <= start <= 4092:
        with pytest.raises(se.Refused):
            part._walk()
    else:
        part._walk()
        assert part.mem == [(start, start + len(gzip), 5, len(gzip) + 8)]
        assert part.frame_before(0)[0] == 0
        assert len(part.frame_before(0)[1]) == start
        assert part.frame_after(0)[0] == start + len(gzip)
        assert len(part.frame_after(0)[1]) == 8


@pytest.mark.parametrize('size', [
    pytest.param(n, marks=pytest.mark.xfail(strict=True,
                 reason='walk accepts an impossible gzip length', raises=pytest.fail.Exception))
    if n in (26, 27) else n for n in edges(26, 28) if 0 <= n < UINT32
])
def test_stored_length_minimum_and_payload_bound(size):
    # Below the 28-byte minimum real member, independently position the
    # footer so that the reader cannot rely only on header/footer equality.
    blob = bytearray(framed(member(b''), stored=size))
    if size in (26, 27):
        struct.pack_into('<I', blob, 44 + size - 6, size)
    part = memory_part(bytes(blob))
    if size == 28:
        part._walk()
        assert part.member_raw(0) == b''
    else:
        with pytest.raises(se.Refused):
            part._walk()


@pytest.mark.parametrize('trim', [0, 1, 7, 8, 9, 17, 18, 19])
def test_walk_requires_entire_member_and_footer(trim):
    raw = seeded(17)
    blob = framed(member(raw))
    part = memory_part(blob[:len(blob) - trim])
    if trim:
        with pytest.raises(se.Refused):
            part._walk()
    else:
        part._walk()
        assert part.member_raw(0) == raw


@pytest.mark.parametrize('gap', [31, 32, 33])
def test_inter_member_frame_stride(gap):
    raw = seeded(7)
    gzip = member(raw)
    # The first eight bytes of the inter-member frame are the first footer.
    blob = framed(gzip) + framed(gzip, gap)[8:]
    part = memory_part(blob)
    part._walk()
    assert len(part.mem) == (2 if gap == 32 else 1)
    if gap == 32:
        assert part.frame_before(1)[0] == 44 + len(gzip)
        assert len(part.frame_before(1)[1]) == 32
        assert part.offs == [0, 7, 14]
        assert part.member_raw(1) == raw


@pytest.mark.parametrize('size', [n for n in edges(8, UINT32 - 1) if 0 <= n < UINT32])
def test_member_isize_and_joined_offsets(size):
    raw = seeded(8)
    gzip = member(raw)
    altered = gzip[:-4] + struct.pack('<I', size)
    part = memory_part(framed(altered) + framed(altered, 32)[8:])
    part._walk()
    assert part.offs == [0, size, 2 * size]
    if size == 8:
        assert part.member_raw(1) == raw
    else:
        with pytest.raises(se.Refused, match='CRC/ISIZE/length'):
            part.member_raw(1)


@pytest.mark.parametrize('size', [7, 8, 9, 10, 17, 18, 19])
def test_unchecked_member_trailer_width(size):
    part = memory_part(member(b'')[:size])
    part.mem = [(0, size, 0, size + 8)]
    # NOTE: check=False also disables the EOF and trailer checks.
    assert part.member_raw(0, check=False) == b''


@pytest.mark.parametrize('sector', [512, 4096])
@pytest.mark.parametrize('method', ['stored', 'payload'])
def test_paged_reads_and_sector_mapping(monkeypatch, sector, method):
    raw = seeded(65249 + 23)
    part = memory_part(raw)
    del part.payload
    part.ss = sector
    part.size = len(raw)
    part.full = 1
    part.N_last = part.cap_last = 23
    part.plen = 64896 + 23
    part.chain = list(reversed(range((len(raw) + sector - 1) // sector)))
    part.fp = SimpleNamespace(fileno=lambda: 275)
    physical = {
        (s + 1) * sector: raw[k * sector:(k + 1) * sector]
        for k, s in enumerate(part.chain)
    }

    def pread(fd, count, offset):
        assert fd == 275
        start = offset // sector * sector
        within = offset - start
        assert 0 < count <= sector - within
        return physical[start][within:within + count]

    monkeypatch.setattr(se.os, 'pread', pread)
    want = raw if method == 'stored' else raw[:64896] + raw[65249:]
    for offset in edges(sector, 64896, 65249, len(want)):
        if offset < 0:
            continue
        for count in edges(sector, 64896, 65249, len(want)):
            assert getattr(part, method)(offset, count) == want[offset:offset + max(0, count)]


@pytest.mark.parametrize('size', [n for n in edges(4096, 65249, 2 * 65249) if n < 200000])
@pytest.mark.parametrize('sector', [512, 4096])
def test_constructor_cutoff_and_page_remainder(monkeypatch, size, sector):
    fat = list(range(1, 400)) + [-2]
    ole = SimpleNamespace(direntries=[SimpleNamespace(size=size, isectStart=0)],
                          _find=lambda name: 0, fat=fat,
                          sectorsize=sector, minisectorcutoff=4096)
    monkeypatch.setitem(sys.modules, 'olefile', SimpleNamespace())
    monkeypatch.setitem(sys.modules, 'ecc', SimpleNamespace(data_capacity=lambda n: n - 1))
    monkeypatch.setattr(se, 'open', lambda *args: io.BytesIO(), raising=False)
    monkeypatch.setattr(se.SegPart, '_walk', lambda self: None)
    if size < 4096:
        with pytest.raises(se.Refused, match='mini stream'):
            se.SegPart('synthetic', 'part', ole)
        return
    part = se.SegPart('synthetic', 'part', ole)
    full, remainder = divmod(size, 65249)
    assert part.npages() == full + bool(remainder)
    assert part.plen == 64896 * full + max(0, remainder - 1)
    for p in edges(full):
        assert part.page_len(p) == (65249 if p < full else remainder)
        assert part.page_cap(p) == (64896 if p < full else max(0, remainder - 1))


@pytest.mark.parametrize('start', edges(2))
@pytest.mark.parametrize('size', [1023, 1024, 1025, 2**31, 2**32, 2**63])
def test_sector_chain_length(monkeypatch, start, size):
    ole = SimpleNamespace(direntries=[SimpleNamespace(size=size, isectStart=start)],
                          _find=lambda name: 0, fat=[1, -2],
                          sectorsize=512, minisectorcutoff=0)
    monkeypatch.setitem(sys.modules, 'olefile', SimpleNamespace())
    monkeypatch.setitem(sys.modules, 'ecc', SimpleNamespace(data_capacity=lambda n: n))
    monkeypatch.setattr(se, 'open', lambda *args: io.BytesIO(), raising=False)
    monkeypatch.setattr(se.SegPart, '_walk', lambda self: None)
    if start == 0 and size <= 1024:
        assert se.SegPart('synthetic', 'part', ole).chain == [0, 1]
    else:
        with pytest.raises(se.Refused, match='shorter than the stream'):
            se.SegPart('synthetic', 'part', ole)


def session_with_members(*raws):
    offsets = [0]
    for raw in raws:
        offsets.append(offsets[-1] + len(raw))
    sess = se.Session.__new__(se.Session)
    sess.sp = SimpleNamespace(offs=offsets, jlen=offsets[-1],
                              mem=[(0, 0, len(raw), 0) for raw in raws],
                              member_raw=lambda k: raws[k])
    sess.J = se.Joined(sess.sp)
    sess.ctx = SimpleNamespace(W=4, hs=16, IDF='<I')
    sess.edits, sess.touched, sess.occ = [], set(), {}
    sess.firstrec = 0
    sess.pn = 'synthetic'
    return sess


@pytest.mark.parametrize('cache', edges(64))
def test_default_cache_boundary(cache):
    raws = tuple(seeded(1, i) for i in range(66))
    sess = session_with_members(*raws)
    joined = se.Joined(sess.sp, cache)
    for k, raw in enumerate(raws):
        assert joined.raw(k) == raw
    assert list(joined.c) == list(range(66 - min(66, max(cache, 0)), 66))
    assert joined.touched == set(range(66))
    assert se.Joined(sess.sp).cache == 64


@pytest.mark.parametrize('fmt,bits', [('<I', 32), ('<Q', 64)])
@pytest.mark.parametrize('eid', [
    bug(-1, 'negative unsigned element ID leaks struct.error', struct.error),
    *[n for n in edges(INT32, UINT32) if 0 <= n < UINT32],
])
def test_unsigned_element_id_encoding(monkeypatch, fmt, bits, eid):
    sess = session_with_members(seeded(1))
    sess.ctx.IDF = fmt

    def occurrences(sp, patterns, workers):
        assert patterns == [eid.to_bytes(bits // 8, 'little')]
        return {patterns[0]: [3]}

    sess.workers = 1
    monkeypatch.setattr(se, 'occurrences', occurrences)
    if eid < 0:
        with pytest.raises(se.Refused):
            sess.ids_occ([eid])
    else:
        assert sess.ids_occ([eid]) == {eid: [3]}


@pytest.mark.parametrize('fmt,eid', [
    pytest.param('<I', n, marks=pytest.mark.xfail(
        strict=True, reason='unsigned ID overflow leaks struct.error', raises=struct.error))
    for n in (UINT32, UINT32 + 1, 2**63)
] + [
    ('<Q', n) for n in (UINT32, UINT32 + 1, 2**63, 2**64 - 2, 2**64 - 1)
] + [
    pytest.param('<Q', n, marks=pytest.mark.xfail(
        strict=True, reason='unsigned ID overflow leaks struct.error', raises=struct.error))
    for n in (2**64, 2**64 + 1)
])
def test_unsigned_element_id_upper_edge(monkeypatch, fmt, eid):
    sess = session_with_members(seeded(1))
    sess.ctx.IDF = fmt
    sess.workers = 1
    width = struct.calcsize(fmt)
    monkeypatch.setattr(se, 'occurrences', lambda sp, pats, workers: {
        p: [1] for p in pats if int.from_bytes(p, 'little') == eid})
    if eid >= 1 << (8 * width):
        with pytest.raises(se.Refused):
            sess.ids_occ([eid])
    else:
        assert sess.ids_occ([eid]) == {eid: [1]}


@pytest.mark.parametrize('length', [
    bug(n, 'negative replacement length inserts bytes', pytest.fail.Exception)
    if n < 0 else n for n in edges(8)
])
def test_edit_member_end(length):
    raw = seeded(8)
    replacement = seeded(2, 276)
    sess = session_with_members(raw, seeded(8, 277))
    sess.edits = [(0, length, replacement, 'synthetic')]
    if not 0 <= length <= 8:
        with pytest.raises(se.Refused):
            sess.dirty_raws()
    else:
        assert sess.dirty_raws() == {0: replacement + raw[length:]}


@pytest.mark.parametrize('offset', [
    bug(n, 'negative edit offset mutates the last member', pytest.fail.Exception)
    if n < 0 else bug(n, 'out-of-range edit leaks IndexError', IndexError)
    if n >= 16 else n for n in edges(8, 16)
])
def test_edit_start_boundary(offset):
    raw = seeded(8)
    replacement = seeded(1, 276)
    sess = session_with_members(raw, raw)
    sess.edits = [(offset, 1, replacement, 'synthetic')]
    if not 0 <= offset < 16:
        with pytest.raises(se.Refused):
            sess.dirty_raws()
    else:
        index = offset % 8
        assert sess.dirty_raws() == {offset // 8: raw[:index] + replacement + raw[index + 1:]}


@pytest.mark.parametrize('start', [3, 4, 5])
def test_adjacent_edit_overlap(start):
    raw = seeded(8)
    first, second = seeded(2), seeded(1, 277)
    sess = session_with_members(raw)
    sess.edits = [(2, 2, first, 'first'), (start, 1, second, 'second')]
    if start < 4:
        with pytest.raises(se.Refused, match='overlapping'):
            sess.dirty_raws()
    else:
        assert sess.dirty_raws() == {0: raw[:2] + first + raw[4:start] + second + raw[start + 1:]}


def frame_fields(sess, k, x1, x2, trim=0):
    at = 24 if k == 0 else 12
    frame = bytearray(seeded(at + 12))
    struct.pack_into('<I', frame, at, x1)
    struct.pack_into('<I', frame, at + 8, x2)
    sess.sp.frame_before = lambda index: (0, bytes(frame[:len(frame) - trim]))


@pytest.mark.parametrize('maximum', [131087, 131088, 131089])
@pytest.mark.parametrize('length', [131070, 131071, 131072, 131088, 131089, 131090])
def test_resplit_limit(maximum, length):
    orig = struct.pack('<I', UINT32 - 1) + seeded(12)
    new = orig + seeded(length - len(orig))
    sess = session_with_members(orig, seeded(maximum))
    frame_fields(sess, 0, 0, len(orig))
    if length > (131071 if maximum <= 131088 else maximum):
        with pytest.raises(se.Refused, match='member size limit'):
            sess._frame_fields(0, new)
    else:
        assert sess._frame_fields(0, new) == (0, length)


@pytest.mark.parametrize('length', [131087, 131088, 131089])
def test_oversize_original_may_keep_or_shrink(length):
    orig = struct.pack('<I', UINT32 - 1) + seeded(131084)
    sess = session_with_members(orig)
    frame_fields(sess, 0, 0, len(orig))
    new = orig[:length] + seeded(max(0, length - len(orig)))
    if length > len(orig):
        with pytest.raises(se.Refused, match='member size limit'):
            sess._frame_fields(0, new)
    else:
        assert sess._frame_fields(0, new) == (0, length)


@pytest.mark.parametrize('k', [0, 1])
@pytest.mark.parametrize('x1', [n for n in edges(1) if 0 <= n < UINT32])
def test_x1_frame_agreement(k, x1):
    orig = seeded(16)
    sess = session_with_members(orig, orig)
    frame_fields(sess, k, x1, 0)
    if x1 == 1:
        assert sess._frame_fields(k, orig) == (1, 0)
    else:
        with pytest.raises(se.Refused, match='stored X2'):
            sess._frame_fields(k, orig)


@pytest.mark.parametrize('x2', [n for n in edges(1) if 0 <= n < UINT32])
def test_x2_frame_agreement(x2):
    orig = seeded(17)
    sess = session_with_members(orig)
    frame_fields(sess, 0, 1, x2)
    if x2 == 1:
        assert sess._frame_fields(0, orig) == (1, 1)
    else:
        with pytest.raises(se.Refused, match='stored X2'):
            sess._frame_fields(0, orig)


@pytest.mark.parametrize('trim', [
    0, bug(1, 'truncated frame leaks struct.error', struct.error),
])
def test_truncated_legacy_frame(trim):
    sess = session_with_members(seeded(16))
    frame_fields(sess, 0, 1, 0, trim)
    if trim:
        with pytest.raises(se.Refused):
            sess._legacy_check()
    else:
        sess._legacy_check()
        assert sess.firstrec == 0


@pytest.mark.parametrize('width', [4, 8])
@pytest.mark.parametrize('difference', [-2, -1, 0, 1, 2])
def test_legacy_header_rounding(width, difference):
    hs = 12 + width
    sess = session_with_members(seeded(2 * hs + difference))
    sess.ctx.hs = hs
    frame_fields(sess, 0, 2, 0)
    if abs(difference) == 2:
        with pytest.raises(se.Refused, match='legacy member'):
            sess._legacy_check()
    else:
        sess._legacy_check()
        assert sess.mhs == [hs]
        assert sess.member_hs(0) == hs


@pytest.mark.parametrize('link', [n for n in edges(0, 1, 4) if 0 <= n < UINT32])
def test_frame_record_chain_count(link):
    orig = seeded(8) + struct.pack('<I', 0) + seeded(4)
    new = seeded(8) + struct.pack('<I', link) + seeded(8)
    sess = session_with_members(orig)
    frame_fields(sess, 0, 1, 0)
    if link <= 4:
        assert sess._frame_fields(0, new) == (1, 4)
    else:
        with pytest.raises(se.Refused, match='record count would change'):
            sess._frame_fields(0, new)


@pytest.mark.parametrize('length', [
    bug(n, 'undersized record leaks struct.error', struct.error) if n < 16 else n
    for n in (14, 15, 16, 17)
])
@pytest.mark.parametrize('short', [False, True])
def test_modify_record_header_and_next_link(length, short):
    raw = seeded(length + 4)
    sess = session_with_members(raw)
    if length < 16:
        with pytest.raises(se.Refused):
            sess._modify(0, length, {'short': short}, [])
        return
    rec = sess._modify(0, length, {'short': short}, [])
    assert len(rec) == length
    assert int.from_bytes(rec[8:12], 'little') == zlib.adler32(rec[12 if short else 16:])
    if not short:
        assert int.from_bytes(rec[12:16], 'little') == length - 16
    assert sess.dirty_raws()[0] == rec + (length - 16).to_bytes(4, 'little')


@pytest.mark.parametrize('year', edges(2017, 2018, 2020, 2024, 2025, 2026))
def test_fit_year_gate(year):
    sess = session_with_members(seeded(1))
    sess._year = year
    assert sess.fit_allowed() == (year in {2024, 2025, 2026})
    if year not in {2024, 2025, 2026}:
        with pytest.raises(se.Refused, match='fit layout refused'):
            sess.build('fit')


@pytest.mark.parametrize('rawlen', [n for n in edges(2**26) if 0 <= n < UINT32])
@pytest.mark.parametrize('offset', [0, 63, 64, 65])
def test_decode_window_request(rawlen, offset):
    requests = []
    sess = session_with_members(seeded(1))

    def get(start, count):
        requests.append((start, count))
        if len(requests) == 1:
            assert start == offset + 12 and count == 4
            return struct.pack('<I', rawlen)
        return seeded(128)

    sess.J = type('Window', (), {'get': staticmethod(get), '__len__': lambda self: 128})()
    decoder = SimpleNamespace(record=lambda window, k, short: ('record', k + 1))
    sess.ctx.dec = decoder
    assert sess._decode(offset, False) == ('record', offset + 1, [])
    size = 2**20 if rawlen >= 2**26 else max(2**20, 64 + 16 + rawlen + 4096)
    assert requests[1:] == [(max(0, offset - 64), size)]


@pytest.mark.parametrize('remaining', [7, 8, 9])
def test_decode_retry_at_window_tail(remaining):
    sess = session_with_members(seeded(1))
    requests = []

    def get(start, count):
        requests.append(count)
        return seeded(128 if len(requests) == 1 else 256)

    sess.J = type('Window', (), {'get': staticmethod(get), '__len__': lambda self: 256})()
    sess.ctx.dec = SimpleNamespace(record=lambda window, k, short: ('record', 128 - remaining))
    assert sess._decode(0, True) == ('record', 128 - remaining, [])
    assert requests == ([2**20, 16 * 2**20] if remaining < 8 else [2**20])


@pytest.mark.parametrize('count', [0, 1, 399, 400, 401])
@pytest.mark.parametrize('cpus', [None, 1, 11, 12, 13])
def test_scan_worker_threshold(monkeypatch, count, cpus):
    import multiprocessing

    pools, chunks = [], []
    part = SimpleNamespace(mem=[None] * count, path='synthetic', meta=dict)

    class Pool:
        def __init__(self, workers):
            pools.append(workers)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def map(self, fn, args):
            return list(map(fn, args))

    def scan(args):
        members, pats = args
        chunks.append(members)
        return {}, {}

    monkeypatch.setattr(se, '_SCAN', {})
    monkeypatch.setattr(se.SegPart, 'light', lambda *args: part)
    monkeypatch.setattr(se, '_scan_worker', scan)
    monkeypatch.setattr(se.os, 'cpu_count', lambda: cpus)
    monkeypatch.setattr(multiprocessing, 'get_context', lambda key: SimpleNamespace(Pool=Pool))
    assert se.occurrences(part, []) == {}
    workers = min(cpus or 2, 12) if count > 400 else 1
    assert pools == ([workers] if workers > 1 else [])
    assert [k for chunk in chunks for k in chunk] == list(range(count))
    if pools:
        step = (count + workers * 4 - 1) // (workers * 4)
        assert all(len(chunk) == step for chunk in chunks[:-1])
        assert 1 <= len(chunks[-1]) <= step


@pytest.fixture
def parity(monkeypatch):
    # Identity parity exposes the payload handed to the ECC layer.
    monkeypatch.setitem(sys.modules, 'ecc', SimpleNamespace(parity=lambda data, n: data))


@pytest.mark.parametrize('offset', [64895, 64896, 64897])
@pytest.mark.parametrize('width', [0, 1, 2])
def test_fit_pages_at_patch_edges(parity, offset, width):
    source = seeded(64896 + 16)
    part = memory_part(source)
    part.full, part.cap_last, part.N_last = 1, 16, 16
    sess = se.Session.__new__(se.Session)
    sess.sp = part
    patch = seeded(width, 276)
    pages = dict(sess.new_stream_pages([(offset, width, patch)], 0))
    expected = source[:offset] + patch + source[offset + width:]
    # NOTE: the iterator includes pages touched by a patch, even for a
    # zero-width or byte-identical patch.
    assert list(pages) == list(range(offset // 64896, (offset + max(width, 1) - 1) // 64896 + 1))
    for p, data in pages.items():
        assert data == expected[p * 64896:(p + 1) * 64896]


@pytest.mark.parametrize('delta', [-2, -1, 0, 1, 2, 3, 4, 5])
def test_shift_consumes_only_zero_padding(parity, delta):
    source = seeded(64896 + 12) + bytes(4)
    part = memory_part(source)
    part.full, part.cap_last, part.N_last = 1, 16, 16
    sess = se.Session.__new__(se.Session)
    sess.sp = part
    patch = seeded(2 + delta, 276)
    it = sess.new_stream_pages([(64895, 2, patch)], delta)
    if delta > 4:
        assert source[-5] != 0
        with pytest.raises(se.Refused, match='no zero pad'):
            list(it)
    else:
        expected = (source[:64895] + patch + source[64897:] + bytes(max(0, -delta)))[:len(source)]
        assert list(it) == [(0, expected[:64896]), (1, expected[64896:])]


@pytest.mark.xfail(strict=True, reason='empty patch list leaks IndexError', raises=IndexError)
def test_empty_fit_plan_yields_no_pages(parity, monkeypatch):
    sess = session_with_members(seeded(1))
    sess._year = 2024
    sess.touched.add(0)
    monkeypatch.setitem(sys.modules, 'rvtw', SimpleNamespace())
    patches, delta, _ = sess.build('fit')
    assert patches == [] and delta == 0
    assert list(sess.new_stream_pages(patches, delta)) == []


@pytest.mark.parametrize('reported', [
    bug(0, 'zero-byte pwrite acknowledged as complete'),
    bug(1, 'short pwrite acknowledged as complete'),
    2,
])
def test_sector_writer_accounts_for_short_writes(monkeypatch, reported):
    sp = SimpleNamespace(ss=512, chain=[2, 0])
    data = seeded(4)
    sink = bytearray(2048)

    def pwrite(fd, chunk, off):
        count = min(reported, len(chunk))
        sink[off:off + count] = chunk[:count]
        return count

    monkeypatch.setattr(se.os, 'pwrite', pwrite)
    try:
        written = se._pwrite_stream(275, sp, 510, data)
    except (se.Refused, OSError):
        assert reported < 2
    else:
        assert written == 4
        assert sink[2046:2048] + sink[512:514] == data


@pytest.mark.parametrize('position', [64895, 64896, 64897, 64910, 64911, 64912])
def test_page_verifier_rejects_changes_outside_dirty_ranges(position):
    source = seeded(64920)
    output = bytearray(source)
    output[position] ^= 1
    sp, so = memory_part(source), memory_part(bytes(output))
    sp.mem = so.mem = [(64896, 64911, 0, 0)]
    so.full, so.cap_last = 1, len(source) - 64896
    if 64896 <= position < 64911:
        se._check_page_bytes(sp, so, [0, 1], {0})
    else:
        with pytest.raises(se.Refused, match='outside the edited members'):
            se._check_page_bytes(sp, so, [0, 1], {0})


@pytest.mark.parametrize('option', [
    bug(-1, 'negative sentinel becomes positive design option ID'),
    *[n for n in edges(INT32) if n >= 0],
])
def test_design_option_signed_threshold(option):
    sess = session_with_members(seeded(1))
    sess.ctx.sch = SimpleNamespace(by={})
    sess.trace = lambda eid: (0, {'fields': {'m_designOptionId': option}}, [], 0)
    assert se.group_and_option(sess, [9]) == (
        {9: [f'design option {option}']} if 0 <= option < INT32 else {})


@pytest.mark.parametrize('offset', [0, 1, 2])
@pytest.mark.parametrize('digits', [3, 4, 5])
def test_file_version_width_and_utf16_alignment(monkeypatch, offset, digits):
    year = '20261'[:digits]
    data = seeded(offset) + ('Format: ' + year).encode('utf-16le')
    ole = SimpleNamespace(openstream=lambda name: io.BytesIO(data))
    monkeypatch.setitem(sys.modules, 'olefile', SimpleNamespace(OleFileIO=lambda path: ole))
    if digits < 4:
        with pytest.raises(se.Refused, match='cannot read the Revit version'):
            se.file_version('synthetic')
    else:
        assert se.file_version('synthetic') == year[:4]


class MemoryFile(io.BytesIO):
    def fileno(self):
        return 275


@pytest.fixture
def verify_fixture(monkeypatch):
    # Only the external I/O and ECC/array interfaces are doubled. With
    # identical container reads the sector-diff array operations are unused.
    monkeypatch.setitem(sys.modules, 'ecc', SimpleNamespace(check=lambda data: True))
    monkeypatch.setitem(sys.modules, 'numpy', SimpleNamespace(ones=lambda n, dtype: [True] * n))
    monkeypatch.setattr(se.os.path, 'getsize', lambda path: 512)
    monkeypatch.setattr(se, 'open', lambda *args: MemoryFile(), raising=False)
    monkeypatch.setattr(se.os, 'pread', lambda *args: seeded(512))

    def verify(sess, output, pages=()):
        sess.ctx.path = 'source'
        sess.sp.name, sess.sp.ss, sess.sp.chain = 'partition', 512, [0]
        sess.sp.page_len = lambda p: 16
        sess._built_mode = 'shift'
        monkeypatch.setattr(se, 'SegPart', lambda *args: output)
        return se.verify_output(sess, 'output', [], 0, pages)

    return verify


@pytest.mark.parametrize('size', [
    299999,
    bug(300000, 'verification skips undeclared changes in large dirty raws', pytest.fail.Exception),
    bug(300001, 'verification skips undeclared changes in large dirty raws', pytest.fail.Exception),
])
def test_declared_spans_verification_cutoff(size, verify_fixture):
    src = seeded(size)
    altered = bytes([src[0] ^ 1]) + src[1:]
    sess = session_with_members(src)
    sess.dirty_raws = lambda: {0: altered}
    sess.expect, sess.workers, sess.mhs = [], 1, [16]
    out = SimpleNamespace(mem=sess.sp.mem, member_raw=lambda k: altered)
    with pytest.raises(se.Refused, match='outside the declared edits'):
        verify_fixture(sess, out)


@pytest.mark.parametrize('error', [
    0, 0.999e-9, 1e-9, 1.001e-9, -1.001e-9,
    bug(float('nan'), 'NaN origin passes the move readback', pytest.fail.Exception),
    float('inf'),
])
def test_move_readback_tolerance(monkeypatch, verify_fixture, error):
    raw = struct.pack('<3d', error, 0, 0)
    sess = session_with_members(raw)
    sess.ctx.IDF = '<I'
    sess.expect = [(1, 'move', (0, 0, 0), {
        'log': [('Trf.m_or', 0, 24, None)],
        'rec': struct.pack('<3d', 0, 0, 0),
    })]
    sess.workers, sess.mhs = 1, [16]
    sess.occ[1] = [4]
    monkeypatch.setattr(se, 'occurrences_in', lambda sp, near, pats, workers: {pats[0]: []})
    monkeypatch.setattr(se.Session, 'trace',
                        lambda self, eid: (0, {}, [(None, 'Trf.m_or', 0, 24, None)], 24))
    if abs(error) > 1e-9 or error != error:
        with pytest.raises(se.Refused, match='verify: element .* origin'):
            verify_fixture(sess, sess.sp)
    else:
        assert verify_fixture(sess, sess.sp)['readback'] == [(1, 'move', (error, 0, 0))]


@pytest.mark.parametrize('tag', [11, 12, 13, 14, 15, 16, 65535])
@pytest.mark.parametrize('length', [999999, 1000000, 1000001])
def test_template_zone_tag_and_length(tag, length):
    eid, header, zone = 12, 40, 80
    sess = session_with_members(seeded(1))
    sess.ctx.EHT = struct.pack('<H', 13)
    sess.ctx.cls = list(range(3))
    sess.occ[eid] = [4, header, zone]
    sess.trace = lambda eid: (0, {'class': 'Synthetic'}, [], 24)
    sess._decode = lambda *args: ({}, 64, [])
    data = bytearray(seeded(zone + length + 25))
    struct.pack_into('<IH', data, header + 4, 4, 13)
    struct.pack_into('<IH', data, zone + 8, length, tag)
    struct.pack_into('<I', data, zone + 12 + length, length)
    sess.J = BytesView(bytes(data))
    if tag in (12, 14) and length <= 1000000:
        template = sess.template(eid)
        assert template['_zk'] == zone
        assert template['_zone'] == [(zone - 4, length + 16)]
    else:
        with pytest.raises(se.Refused, match='no zone record'):
            sess.template(eid)


class BytesView:
    def __init__(self, data):
        self.data = data

    def __len__(self):
        return len(self.data)

    def get(self, start, count):
        return self.data[start:start + count]


@pytest.mark.parametrize('width', [4, 8])
@pytest.mark.parametrize('tail', [23, 24, 25])
@pytest.mark.parametrize('short', [False, True])
def test_trace_record_end_guard(width, tail, short):
    sess = session_with_members(seeded(1))
    eid, start, tag = 12, 32, 17
    sess.ctx.W, sess.ctx.etags = width, {tag}
    sess.occ[eid] = [start + 4]
    raw = bytearray(seeded(start + tail))
    struct.pack_into('<H', raw, start + 12 + width - (4 if short else 0), tag)
    sess.J = BytesView(bytes(raw))
    record = {'fields': {'m_id': eid}}

    def decode(i, is_short):
        assert (i, is_short) == (start, short)
        return record, start + tail, []

    sess._decode = decode
    if tail < 24:
        with pytest.raises(se.Refused, match='no decodable record'):
            sess.trace(eid)
    else:
        assert sess.trace(eid) == (start, record, [], start + tail)


@pytest.mark.parametrize('difference', [-1, 0, 1])
@pytest.mark.parametrize('mode', ['auto', 'fit', 'shift'])
def test_build_exact_fit_and_shift_frames(monkeypatch, difference, mode):
    original = seeded(5)
    replacement = seeded(5, 276)
    gzip = member(original)
    start, end = 44, 44 + len(gzip)
    part = memory_part(framed(gzip))
    part._walk()
    sess = session_with_members(original)
    sess.sp = part
    sess.J = se.Joined(part)
    sess._year = 2024
    sess.edits = [(0, 5, replacement, 'synthetic')]
    sess._frame_fields = lambda k, raw: (0, len(raw))
    encoded = seeded(len(gzip) + difference, 277)

    def encode(raw, header, target):
        assert raw == replacement
        assert header == gzip[:10]
        if mode != 'shift':
            assert target == len(gzip) - 18
        return encoded

    monkeypatch.setitem(sys.modules, 'rvtw', SimpleNamespace(gz_member=encode))
    if mode != 'shift' and difference:
        with pytest.raises(se.Refused, match='exact-size encoding failed'):
            sess.build(mode)
    else:
        patches, delta, info = sess.build(mode)
        assert delta == difference
        assert info['members'] == [(0, len(gzip), len(encoded), 5, 5)]
        assert (start, end - start, encoded) in patches
        assert patches[0] == (24, 12, struct.pack('<III', 0, len(encoded) + 8, 5))
        if difference:
            assert patches[-1] == (end + 2, 4, struct.pack('<I', len(encoded) + 8))


@pytest.mark.parametrize('size', edges(150 << 20))
def test_save_in_place_dependents_limit(monkeypatch, size):
    monkeypatch.setenv('RVTBALLET_ALLOW_OVERWRITE', '1')
    monkeypatch.delenv('RVTBALLET_ALLOW_GROUP_EDIT', raising=False)
    monkeypatch.delenv('SEGEDIT_DEPENDENTS_MAX_MB', raising=False)
    monkeypatch.setattr(se, '_validated', lambda ops: ops)
    monkeypatch.setattr(se, 'file_version', lambda path: '2024')
    monkeypatch.setattr(se, 'worksharing', lambda path: 'Not enabled')
    core = SimpleNamespace(Config=lambda **kwargs: None, gate_open=lambda *args: True)
    monkeypatch.setattr(se, '_savegate', lambda: (core, None, None, None))
    monkeypatch.setattr(se.os.path, 'getsize', lambda path: size)
    monkeypatch.setattr(sys.modules['rvtballet'], 'save', SimpleNamespace(
        membership=lambda *args: None, risky_membership=lambda *args: {1: ['synthetic']}),
        raising=False)
    monkeypatch.setattr(se, 'open', lambda *args: io.BytesIO(seeded(16)), raising=False)
    reason = 'above 150 MB' if size > 150 << 20 else 'is part of a group'
    with pytest.raises(se.Refused, match=reason):
        se.save_in_place('in-memory', [{'op': 'move', 'eid': 1}])


@pytest.mark.parametrize('size', [
    bug(1023, 'cyclic FAT chain is accepted', pytest.fail.Exception),
    bug(1024, 'cyclic FAT chain is accepted', pytest.fail.Exception),
    1025,
])
def test_fat_cycle_refusal(monkeypatch, size):
    ole = SimpleNamespace(direntries=[SimpleNamespace(size=size, isectStart=0)],
                          _find=lambda name: 0, fat=[0],
                          sectorsize=512, minisectorcutoff=0)
    monkeypatch.setitem(sys.modules, 'olefile', SimpleNamespace())
    monkeypatch.setitem(sys.modules, 'ecc', SimpleNamespace(data_capacity=lambda n: n))
    monkeypatch.setattr(se, 'open', lambda *args: io.BytesIO(), raising=False)
    # The damaged FAT verdict must occur before member parsing.
    monkeypatch.setattr(se.SegPart, '_walk', lambda self: None)
    with pytest.raises(se.Refused):
        se.SegPart('synthetic', 'part', ole)


@pytest.mark.parametrize('width', [2, 4, 8])
@pytest.mark.parametrize('value', [n for n in edges(-INT32, INT32 - 1)
                                   if -INT32 <= n < INT32])
def test_signed_parameter_pack(monkeypatch, width, value):
    sess = session_with_members(seeded(16))
    pid = -5
    entry = (None, 'ParamValueInt.m_paramId', 0, 4, pid)
    sess.trace = lambda eid: (0, {}, [entry], 16)
    sess.expect = []
    module = SimpleNamespace(
        _eid_val=int, _value_entry=lambda *args: (None, 'value', 8, 8 + width, None),
        _check_wall_height_pid=lambda *args: None, EditError=ValueError,
    )
    monkeypatch.setitem(sys.modules, 'rvtballet.edit', module)
    writes = []
    sess._modify = lambda i, q, r, edits, note: writes.extend(edits)
    op = dict(eid=1, pid=pid, kind='Int', value=value)
    if width != 4:
        with pytest.raises(se.Refused, match='value size mismatch'):
            sess.set_num(op)
        assert writes == [] and sess.expect == []
    else:
        assert sess.set_num(op) is None
        assert writes == [(8, 4, value.to_bytes(4, 'little', signed=True))]
        assert sess.expect == [(1, 'num', ('Int', pid), value)]


@pytest.mark.parametrize('available', [
    bug(3, 'truncated long record leaks struct.error', struct.error), 4, 5,
])
def test_decode_length_field_truncation(available):
    sess = session_with_members(seeded(1))
    # The first read is contractually capped at four bytes.
    sess.J = BytesView(seeded(12) + struct.pack('<I', 0)[:available] + seeded(max(0, available - 4)))
    sess.ctx.dec = SimpleNamespace(record=lambda window, offset, short: (None, offset))
    if available < 4:
        with pytest.raises(se.Refused):
            sess._decode(0, False)
    else:
        assert sess._decode(0, False) == (None, 0, [])


@pytest.mark.parametrize('size', [n for n in edges(512, 4096, 1 << 22) if n >= 0])
@pytest.mark.parametrize('short_copy', [False, True])
def test_clone_copy_size_arithmetic(monkeypatch, size, short_copy):
    import fcntl

    reads = []
    source = MemoryFile(seeded(17))
    dest = MemoryFile()

    def open_file(path, mode):
        return source if mode == 'rb' else dest

    def ioctl(*args):
        raise OSError('synthetic unavailable reflink')

    def copy_range(src, dst, count, src_offset, dst_offset):
        reads.append((count, src_offset, dst_offset))
        return 0 if short_copy else count

    monkeypatch.setattr(se, 'open', open_file, raising=False)
    monkeypatch.setattr(fcntl, 'ioctl', ioctl)
    monkeypatch.setattr(se.os, 'fstat', lambda fd: SimpleNamespace(st_size=size))
    monkeypatch.setattr(se.os, 'copy_file_range', copy_range)
    if short_copy and size:
        # Model a contradictory fstat without allocating size bytes.
        with pytest.raises(OSError, match='short copy'):
            se.clone_file('source', 'dest')
    else:
        assert se.clone_file('source', 'dest') == 'copy_file_range'
    assert reads == ([(size, 0, 0)] if size else [])


@pytest.mark.parametrize('size', [n for n in edges(1 << 24) if 0 <= n <= (1 << 24) + 1])
def test_verifier_read_stride(monkeypatch, verify_fixture, size):
    sess = session_with_members(seeded(1))
    sess.expect, sess.workers, sess.mhs = [], 1, [16]
    calls = []
    chunk = seeded(1)

    def pread(fd, count, offset):
        calls.append((count, offset))
        return chunk[:max(0, min(size - offset, 1))]

    monkeypatch.setattr(se.os.path, 'getsize', lambda path: size)
    monkeypatch.setattr(se.os, 'pread', pread)
    assert verify_fixture(sess, sess.sp)['changed_sectors'] == 0
    assert calls == [(1 << 24, offset)
                     for offset in range(0, size, 1 << 24) for _ in range(2)]


@pytest.mark.parametrize('crc', [n for n in edges(zlib.crc32(seeded(8))) if 0 <= n < UINT32])
def test_gzip_crc_field(crc):
    raw = seeded(8)
    gzip = member(raw)
    part = memory_part(framed(gzip[:-8] + struct.pack('<II', crc, len(raw))))
    part._walk()
    if crc == zlib.crc32(raw):
        assert part.member_raw(0) == raw
    else:
        with pytest.raises(se.Refused, match='CRC/ISIZE/length'):
            part.member_raw(0)


@pytest.mark.parametrize('difference', [-1, 0, 1])
def test_footer_length_agreement(difference):
    gzip = member(seeded(8))
    part = memory_part(framed(gzip, footer=len(gzip) + 8 + difference))
    if difference:
        with pytest.raises(se.Refused, match='footer .* disagrees'):
            part._walk()
    else:
        part._walk()
        assert part.member_raw(0) == seeded(8)


@pytest.mark.parametrize('width', [0, 1, 2])
@pytest.mark.parametrize('flag', [0, 1, 2, 255])
def test_geometry_lock_flag_width(monkeypatch, width, flag):
    raw = bytes([flag]) + seeded(2)
    sess = session_with_members(raw)
    monkeypatch.setitem(sys.modules, 'rvtballet.edit',
                        SimpleNamespace(MOVE_VM_VERIFIED={'FamilyInstance'}))
    template = {'cls': 'FamilyInstance',
                '_rlog': [(None, 'Element.m_locked', 0, width, None)]}
    if width == 1 and flag:
        with pytest.raises(se.Refused, match='is pinned'):
            sess._guards_geom(1, template, 'move')
    else:
        assert sess._guards_geom(1, template, 'move') is None


@pytest.mark.parametrize('difference', [-1, 0, 1])
@pytest.mark.parametrize('component', ['rec', 'hdr', 'item'])
def test_geometry_replacement_size_gate(difference, component):
    old = seeded(12)
    template = dict(rec=old, hdr=old, item=old, _i=0, _q=12, _hk=16, _zone=[])
    sess = session_with_members(seeded(64))
    sess.occ[1] = [32]
    source = bytearray(sess.sp.member_raw(0))
    source[32:44] = old
    sess.J = se.Joined(session_with_members(bytes(source)).sp)
    args = dict(rec=old, hdr=old, item=old)
    args[component] = seeded(len(old) + difference)
    if difference:
        with pytest.raises(se.Refused, match='size-changing geometry edit'):
            sess._apply_geom(1, template, **args)
        assert sess.edits == [] and sess.touched == set()
    else:
        assert sess._apply_geom(1, template, **args) is None
        assert sess.touched == {0}


@pytest.mark.parametrize('candidates', [0, 1, 2])
def test_numeric_parameter_candidate_count(monkeypatch, candidates):
    sess = session_with_members(seeded(16))
    entries = [(None, 'ParamValueDouble.m_paramId', 0, 4, pid) for pid in (1, 2)]
    sess.trace = lambda eid: (0, {}, entries, 16)
    sess.expect = []
    monkeypatch.setitem(sys.modules, 'rvtballet.edit', SimpleNamespace(
        _eid_val=int, _value_entry=lambda *args: (None, 'value', 4, 12, None),
        _check_wall_height_pid=lambda *args: None, EditError=ValueError))
    writes = []
    sess._modify = lambda i, q, r, edits, note: writes.extend(edits)
    op = dict(eid=1, kind='Double', pids=list(range(1, 1 + candidates)), value=1.5)
    if candidates != 1:
        with pytest.raises(se.Refused, match=f'{candidates} candidate ids'):
            sess.set_num(op)
        assert writes == []
    else:
        sess.set_num(op)
        assert writes == [(4, 8, struct.pack('<d', 1.5))]
