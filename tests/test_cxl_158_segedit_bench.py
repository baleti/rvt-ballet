"""Scaling checks for the in-memory segment reader and writer stages."""

import random
import struct
import sys
import time
import tracemalloc
import zlib
from types import SimpleNamespace

import pytest

from rvtballet import segedit


GZIP_HEADER = bytes.fromhex("1f8b080000000000000b")
MEMBER_BYTES = 1024


def gzip_member(raw, header=GZIP_HEADER, target=None):
    assert target is None  # The synthetic encoder supports shift layout only.
    encoder = zlib.compressobj(9, zlib.DEFLATED, -15)
    return (header + encoder.compress(raw) + encoder.flush()
            + struct.pack("<II", zlib.crc32(raw), len(raw)))


def partition(monkeypatch, count, *, malformed=False):
    rng = random.Random(158)
    raws = [rng.randbytes(MEMBER_BYTES) for _ in range(count)]
    head = bytearray(rng.randbytes(44))
    payload = head
    for k, raw in enumerate(raws):
        member = gzip_member(raw)
        stored_len = len(member) + 8
        fields = 24 if k == 0 else len(payload) - 20
        struct.pack_into("<III", payload, fields, 0,
                         0 if malformed and k == 1 else stored_len, len(raw))
        payload.extend(member)
        frame = bytearray(rng.randbytes(32))
        struct.pack_into("<I", frame, 2, stored_len)
        payload.extend(frame)

    # Full pages with synthetic parity bytes and a contiguous sector chain.
    cap, stored = segedit.PAGE_PAYLOAD, segedit.PAGE_STORED
    full = (len(payload) + cap - 1) // cap
    payload.extend(rng.randbytes(full * cap - len(payload)))
    image = rng.randbytes(4096) + b"".join(
        payload[a:a + cap] + rng.randbytes(stored - cap)
        for a in range(0, len(payload), cap)
    )

    monkeypatch.setattr(segedit.os, "pread", lambda fd, n, a: image[a:a + n])
    part = segedit.SegPart.__new__(segedit.SegPart)
    part.path, part.name, part.fp = "<memory>", "Partitions/0", SimpleNamespace(fileno=lambda: 0)
    part.size, part.ss = full * stored, 4096
    part.chain = range((part.size + part.ss - 1) // part.ss)
    part.full, part.N_last, part.cap_last, part.plen = full, 0, 0, len(payload)
    return part, raws


@pytest.fixture
def boundaries(monkeypatch):
    monkeypatch.setattr(segedit, "_paths", lambda: None)
    monkeypatch.setattr(segedit, "_SCAN", {})

    def light(cls, path, meta):
        part = cls.__new__(cls)
        part.__dict__.update(meta, path=path, fp=SimpleNamespace(fileno=lambda: 0))
        return part

    monkeypatch.setattr(segedit.SegPart, "light", classmethod(light))
    monkeypatch.setitem(sys.modules, "rvtw", SimpleNamespace(gz_member=gzip_member))
    # Keep page mapping and assembly in scope, independent of ECC computation.
    monkeypatch.setitem(sys.modules, "ecc", SimpleNamespace(parity=lambda data, size: data))
    return monkeypatch


class ScalingRegression(AssertionError):
    pass


class DamagedRunAccepted(AssertionError):
    pass


def benchmark(make_case, n, peak_per_byte):
    timings, peaks, sizes = [], [], []
    for count in (n, 2 * n, 4 * n, 8 * n):
        size, run, check = make_case(count)
        samples = []
        for _ in range(3):
            start = time.perf_counter()
            result = run()
            samples.append(time.perf_counter() - start)
            check(result)
            del result
        timings.append(min(samples))

        tracemalloc.start()
        try:
            result = run()
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        check(result)
        del result
        sizes.append(size)
        peaks.append(peak)
    ratio = timings[-1] / timings[0]
    print(f"seconds={timings}, sizes={sizes}, peaks={peaks}, ratio={ratio:.2f}")
    for size, peak in zip(sizes, peaks):
        assert peak < peak_per_byte * size
    assert timings[-1] < 3
    if ratio >= 20:
        raise ScalingRegression(f"8n/n = {ratio:.2f}, expected below 20")


@pytest.mark.parametrize("stage", ["walk", "joined", "scan", "dirty", "build"])
def test_segment_stages_scale(boundaries, stage):
    def make_case(count):
        part, raws = partition(boundaries, count)
        part._walk()
        total = count * MEMBER_BYTES
        joined = b"".join(raws)
        marker = raws[-1][100:116]
        replacement = random.Random(159).randbytes(1)
        edits = [(k * MEMBER_BYTES + 100, 1, replacement, "") for k in range(count)]

        def session():
            s = segedit.Session.__new__(segedit.Session)
            s.sp, s.J = part, segedit.Joined(part)
            s.edits, s.touched = edits, set()
            s.ctx, s.firstrec = SimpleNamespace(hs=16), 0
            return s

        def check_walk(result):
            assert len(result.mem) == count
            assert result.jlen == total

        def check_joined(result):
            assert result == joined

        def check_scan(result):
            assert result == {marker: [total - MEMBER_BYTES + 100]}

        def check_dirty(result):
            assert len(result) == count
            assert result[count - 1] == raws[-1][:100] + replacement + raws[-1][101:]

        def check_build(result):
            patches, delta, info = result
            assert info["dirty"] == [0]
            assert zlib.decompress(patches[-1][2], wbits=31) == (
                raws[0][:100] + replacement + raws[0][101:]
            )
            assert delta == sum(len(new) - old for _, old, new in patches)

        def walk():
            reader = segedit.SegPart.light(part.path, part.meta())
            reader._walk()
            return reader

        def build():
            s = session()
            s.edits = edits[:1]
            return s.build("shift")

        run, check = {
            "walk": (walk, check_walk),
            "joined": (lambda: segedit.Joined(part).get(0, total), check_joined),
            "scan": (lambda: segedit.occurrences(part, [marker], workers=1), check_scan),
            "dirty": (lambda: session().dirty_raws(), check_dirty),
            "build": (build, check_build),
        }[stage]
        return total, run, check

    benchmark(make_case, 128, PEAK_LIMITS[stage])


def page_case(count, *, dense, verify=False):
    rng = random.Random(160)
    data = rng.randbytes(count * segedit.PAGE_PAYLOAD)
    part = SimpleNamespace(
        plen=len(data), npages=lambda: count,
        page_cap=lambda p: segedit.PAGE_PAYLOAD,
        page_len=lambda p: segedit.PAGE_STORED,
        payload=lambda a, n: data[a:a + n],
    )
    if verify:
        output = bytes(bytearray(data))
        readback = SimpleNamespace(
            plen=len(output), page_cap=part.page_cap,
            payload=lambda a, n: output[a:a + n],
        )
        pages = range(count)

        def check_verified(result):
            assert result is None

        return (len(data),
                lambda: segedit._check_page_bytes(part, readback, pages, set()),
                check_verified)

    s = segedit.Session.__new__(segedit.Session)
    s.sp = part
    if dense:
        patches = [(p * segedit.PAGE_PAYLOAD + 5, 1, rng.randbytes(1))
                   for p in range(count)]
        delta = 0
    else:
        patches = [(5, 1, b"")]
        delta = -1
    expected = bytearray(data)
    for offset, old, new in reversed(patches):
        expected[offset:offset + old] = new
    if delta:
        expected.append(0)

    def check(result):
        assert [p for p, _ in result] == list(range(count))
        assert b"".join(page for _, page in result) == expected

    # NOTE: Pages are selected by patch coverage or nonzero delta, so the
    # generator can emit a page even if the supplied patch leaves it identical.
    return len(data), lambda: list(s.new_stream_pages(patches, delta)), check


def test_shift_page_assembly_scales(boundaries):
    benchmark(lambda count: page_case(count, dense=False), 32, PEAK_LIMITS["shift"])


def test_page_byte_verification_scales(boundaries):
    benchmark(lambda count: page_case(count, dense=False, verify=True),
              32, PEAK_LIMITS["verify"])


@pytest.mark.xfail(strict=True, raises=ScalingRegression,
                   reason="new_stream_pages rebuilds and scans all patches per page")
def test_dense_page_assembly_scales(boundaries):
    benchmark(lambda count: page_case(count, dense=True), 64, PEAK_LIMITS["dense"])


@pytest.mark.xfail(strict=True, raises=ScalingRegression,
                   reason="occurrences scans each member separately for every pattern")
def test_scan_with_growing_pattern_count_scales(boundaries):
    def make_case(count):
        part, raws = partition(boundaries, count)
        part._walk()
        patterns = [raw[100:116] for raw in raws]
        expected = {p: [k * MEMBER_BYTES + 100] for k, p in enumerate(patterns)}

        def check(result):
            assert result == expected

        return (count * (MEMBER_BYTES + 16),
                lambda: segedit.occurrences(part, patterns, workers=1), check)

    benchmark(make_case, 64, PEAK_LIMITS["many_patterns"])


@pytest.mark.xfail(strict=True, raises=DamagedRunAccepted,
                   reason="a second gzip member with invalid stored length is silently ignored")
def test_walk_refuses_malformed_second_member(boundaries):
    part, raws = partition(boundaries, 2, malformed=True)
    second = 44 + len(gzip_member(raws[0])) + 32
    assert part.payload(second, 10) == GZIP_HEADER
    assert struct.unpack("<I", part.payload(second - 16, 4))[0] == 0
    try:
        part._walk()
    except segedit.Refused:
        return
    raise DamagedRunAccepted(f"accepted a damaged second header: {part.mem}")


# Three times the largest observed peak/input ratio, rounded up.
PEAK_LIMITS = {
    "walk": 0.6,
    "joined": 8.1,
    "scan": 2.3,
    "dirty": 8.5,
    "build": 7.0,
    "shift": 3.2,
    "verify": 0.3,
    "dense": 3.1,
    "many_patterns": 4.2,
}
