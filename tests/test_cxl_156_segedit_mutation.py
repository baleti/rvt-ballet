"""Exercise segment reader and writer decisions with seeded, in-memory bytes."""

from pathlib import Path
import random
import struct
import sys
from types import ModuleType, SimpleNamespace
import zlib

import pytest

from rvtballet import segedit


@pytest.fixture(scope="module")
def source():
    return Path(segedit.__file__).read_text(encoding="utf-8")


def assert_mutation_killed(source, tmp_path, old, new, exercise, expected):
    """Require the same behavioral assertion to pass on stock code and fail on the mutant."""
    assert source.count(old) == 1, old
    path = tmp_path / "segedit_mutant.py"
    path.write_text(source.replace(old, new, 1), encoding="utf-8")
    mutant = ModuleType("segedit_mutant")
    exec(compile(path.read_text(encoding="utf-8"), str(path), "exec"), mutant.__dict__)

    def outcome(module):
        try:
            return exercise(module)
        except module.Refused as exc:
            return ("refused", str(exc))

    assert outcome(segedit) == expected
    # Evaluate outside raises so unrelated exceptions inside the mutant do not count.
    mutated = outcome(mutant)
    with pytest.raises(AssertionError):
        assert mutated == expected


def gzip_parts(seed=156):
    rng = random.Random(seed)
    raw = rng.randbytes(32)
    header = bytes.fromhex("1f8b080000000000000b")
    encoder = zlib.compressobj(wbits=-15)
    body = encoder.compress(raw) + encoder.flush()
    trailer = struct.pack("<II", zlib.crc32(raw), len(raw))
    return rng, raw, header, body, trailer


def memory_part(module, payload, mem=()):
    part = module.SegPart.__new__(module.SegPart)
    part.payload = lambda offset, size: payload[offset:offset + size]
    part.name = "synthetic"
    part.plen = len(payload)
    part.mem = mem
    return part


@pytest.mark.parametrize(
    "case,old,new",
    [
        ("header", "z[:10] != bytes.fromhex('1f8b080000000000000b')", "False"),
        ("unchecked-header", "and check: raise Refused('member %d has", "and not check: raise Refused('member %d has"),
        ("unfinished", "if not d.eof or", "if False or"),
        ("unused", "or d.unused_data or", "or False or"),
        ("crc", "(zlib.crc32(raw) & 0xffffffff) != crc", "False"),
        ("isize", "or len(raw) != isz:", "or False:"),
        ("unchecked-trailer", "        if check:\n", "        if not check:\n"),
    ],
    ids=["header", "unchecked-header", "unfinished", "unused", "crc", "isize", "unchecked-trailer"],
)
def test_member_raw_mutations(source, tmp_path, case, old, new):
    rng, raw, header, body, trailer = gzip_parts()
    check = not case.startswith("unchecked")
    if case.endswith("header"):
        header = header[:9] + bytes([header[9] ^ rng.randrange(1, 256)])
        refusal = "member 0 has an unexpected gzip header"
    else:
        refusal = "member 0 of synthetic is damaged (CRC/ISIZE/length)"
        if case == "unfinished":
            # A complete stored block with BFINAL=0 emits all raw bytes without EOF.
            body = struct.pack("<BHH", 0, len(raw), len(raw) ^ 0xffff) + raw
        elif case == "unused":
            body += rng.randbytes(1)
        elif case in ("crc", "unchecked-trailer"):
            trailer = struct.pack("<II", zlib.crc32(raw) ^ 1, len(raw))
        else:
            trailer = struct.pack("<II", zlib.crc32(raw), len(raw) + 1)
    blob = header + body + trailer

    def exercise(module):
        return memory_part(module, blob, [(0, len(blob), len(raw), len(blob) + 8)]).member_raw(0, check)

    assert_mutation_killed(source, tmp_path, old, new, exercise, ("refused", refusal) if check else raw)


@pytest.mark.parametrize(
    "case,old,new",
    [
        ("exact-end", "end + 8 > self.plen", "end + 8 >= self.plen"),
        ("short-length", "sl < 26 or", "sl < 25 or"),
        ("footer", "struct.unpack_from('<I', tr, 10)[0] != sl", "False"),
        ("no-magic", "if st0 < 0:", "if False:"),
    ],
    ids=["exact-end", "short-length", "footer", "no-magic"],
)
def test_member_walk_mutations(source, tmp_path, case, old, new):
    rng, raw, header, body, trailer = gzip_parts()
    member = header + body + trailer
    length = len(member) + 8
    if case == "short-length":
        # There is still enough data for the parser's fixed-size trailer read.
        length = 25
    frame, footer = bytearray(rng.randbytes(44)), bytearray(rng.randbytes(8))
    struct.pack_into("<I", frame, 28, length)
    struct.pack_into("<I", footer, 2, length + (case == "footer"))
    blob = bytes(frame) + member + footer

    if case == "short-length":
        blob = bytearray(blob)
        struct.pack_into("<I", blob, 44 + length - 6, length)
        blob = bytes(blob)
    elif case == "no-magic":
        blob = rng.randbytes(len(blob))
        assert segedit.GZ not in blob

    def exercise(module):
        part = memory_part(module, blob)
        part._walk()
        return part.mem, part.offs

    expected = {
        "exact-end": ([(44, 44 + len(member), len(raw), length)], [0, len(raw)]),
        "short-length": ("refused", "no members in synthetic"),
        "footer": ("refused", f"segment footer of member 0 disagrees with its header ({length})"),
        "no-magic": ("refused", "no gzip member at the start of synthetic"),
    }
    assert_mutation_killed(source, tmp_path, old, new, exercise, expected[case])


@pytest.mark.parametrize(
    "case,old,new",
    [
        ("adjacent", "a[0] + a[1] > b[0]", "a[0] + a[1] >= b[0]"),
        ("overlap", "a[0] + a[1] > b[0]", "False"),
        ("exact-end", "off + oldlen > self.sp.offs[k + 1]", "off + oldlen >= self.sp.offs[k + 1]"),
        ("crossing", "off + oldlen > self.sp.offs[k + 1]", "False"),
        ("touched-only", "if k not in raws: raws[k] =", "if k in raws: raws[k] ="),
    ],
    ids=["adjacent", "overlap", "exact-end", "crossing", "touched-only"],
)
def test_dirty_raws_mutations(source, tmp_path, case, old, new):
    rng = random.Random(157)
    left, right, replacement, second = (rng.randbytes(n) for n in (8, 8, 2, 2))
    edits = {
        "adjacent": [(2, 2, replacement, ""), (4, 2, second, "")],
        "overlap": [(2, 3, replacement, ""), (4, 2, second, "")],
        "exact-end": [(6, 2, replacement, "")],
        "crossing": [(7, 2, replacement, "synthetic")],
        "touched-only": [],
    }
    expected = {
        "adjacent": {0: left[:2] + replacement + second + left[6:]},
        "overlap": ("refused", "overlapping edits at 2 and 4"),
        "exact-end": {0: left[:6] + replacement},
        "crossing": ("refused", "edit (synthetic) crosses the boundary of member 0"),
        "touched-only": {1: right},
    }

    def exercise(module):
        session = module.Session.__new__(module.Session)
        session.sp = SimpleNamespace(offs=[0, 8, 16], member_raw=(left, right).__getitem__)
        session.J = module.Joined(session.sp)
        session.edits = edits[case]
        session.touched = {1} if case == "touched-only" else set()
        return session.dirty_raws()

    assert_mutation_killed(source, tmp_path, old, new, exercise, expected[case])


@pytest.mark.parametrize(
    "case,old,new",
    [
        ("x2", "if len(orig) - hs * x1o != x2o:", "if False:"),
        ("old-count", "if walk(orig) != x1o:", "if False:"),
        ("new-count", "if x1 != x1o:", "if False:"),
        ("exact-limit", "if len(new_raw) > max(limit, len(orig)):", "if len(new_raw) >= max(limit, len(orig)):"),
        ("over-limit", "131071 if max(m[2]", "131072 if max(m[2]"),
    ],
    ids=["x2", "old-count", "new-count", "exact-limit", "over-limit"],
)
def test_frame_field_mutations(source, tmp_path, case, old, new):
    rng = random.Random(158)

    def record(size, valid=True):
        data = bytearray(rng.randbytes(size))
        struct.pack_into("<I", data, 8, size - 16 + (not valid))
        return bytes(data)

    raw = record(32, valid=case != "old-count")
    new_size = {"exact-limit": 131071, "over-limit": 131072}.get(case, 33)
    updated = record(new_size, valid=case != "new-count")
    frame = bytearray(rng.randbytes(44))
    struct.pack_into("<I", frame, 24, 1)
    struct.pack_into("<I", frame, 32, 16 + (case == "x2"))

    def exercise(module):
        session = module.Session.__new__(module.Session)
        session.ctx = SimpleNamespace(hs=16)
        session.firstrec = 0
        session.sp = SimpleNamespace(mem=[(0, 0, len(raw), 0)], frame_before=lambda k: (0, frame))
        session.J = SimpleNamespace(raw=lambda k: raw)
        return session._frame_fields(0, updated)

    expected = {
        "x2": ("refused", "member 0: stored X2 17 is not ISIZE - hs*X1 (16); frame semantics unknown here"),
        "old-count": ("refused", "member 0: record-chain walk (0) does not reproduce the stored X1 (1)"),
        "new-count": ("refused", "member 0: record count would change (1 -> 0)"),
        "exact-limit": (1, 131055),
        "over-limit": ("refused", "member 0 would exceed the member size limit (131072 > 131071, original 32): re-split not handled"),
    }
    assert_mutation_killed(source, tmp_path, old, new, exercise, expected[case])


@pytest.mark.xfail(strict=True, raises=IndexError, reason="empty patch list is indexed before yielding pages")
def test_no_patches_yield_no_pages(monkeypatch):
    monkeypatch.setattr(segedit, "_paths", lambda: None)
    # ECC should never be called when there are no pages to rebuild.
    monkeypatch.setitem(sys.modules, "ecc", ModuleType("ecc"))
    session = segedit.Session.__new__(segedit.Session)
    session.sp = memory_part(segedit, random.Random(159).randbytes(16))
    assert list(session.new_stream_pages([], 0)) == []


@pytest.mark.xfail(strict=True, reason="short pwrite is counted as a full write")
def test_sector_write_handles_short_pwrite(monkeypatch):
    rng = random.Random(160)
    sector = bytearray(rng.randbytes(8))
    data = rng.randbytes(4)
    assert data[2:] != sector[2:4]

    def short_pwrite(fd, chunk, offset):
        assert fd == 10
        assert 8 <= offset < 16
        count = min(len(chunk), 2)
        start = offset - 8
        sector[start:start + count] = chunk[:count]
        return count

    monkeypatch.setattr(segedit.os, "pwrite", short_pwrite)
    part = SimpleNamespace(ss=8, chain=[0])
    try:
        written = segedit._pwrite_stream(10, part, 0, data)
    except OSError:
        return  # A clean refusal is also safe.
    assert (written, sector[:4]) == (len(data), data)
