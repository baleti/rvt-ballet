"""Synthetic save-as integration through real CFB sectors and gzip members."""

import copy
import hashlib
import random
import struct
import sys
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType, SimpleNamespace
import zlib

import pytest

from rvtballet import gzcheck, segedit, stable


SECTOR = 4096
PAGE = 65249
CAPACITY = 64896
TAIL_PAGE = 8192
CHECKSUM = 32
FREE = 0xFFFFFFFF
END = 0xFFFFFFFE
PART = "Partitions/0"
GZIP_HEADER = bytes.fromhex("1f8b080000000000000b")
RECORD = struct.Struct("<IIIIHii")
PID = -123


def cfb(stream, rng):
    """Build a v4 compound file with a shuffled chain and a metadata stream."""
    metadata = "Format: 2026\r\n".encode("utf-16le")
    metadata += rng.randbytes(SECTOR - len(metadata))
    header = bytearray(SECTOR)
    header[:8] = bytes.fromhex("d0cf11e0a1b11ae1")
    struct.pack_into("<5H", header, 24, 0x3E, 4, 0xFFFE, 12, 6)
    struct.pack_into("<9I", header, 40, 1, 1, 1, 0, 4096, END, 0, END, 0)
    struct.pack_into("<109I", header, 76, 0, *([FREE] * 108))

    count = (len(stream) + SECTOR - 1) // SECTOR
    chain = list(range(3, 3 + count))
    rng.shuffle(chain)
    fat = [FREE] * (SECTOR // 4)
    fat[:3] = [0xFFFFFFFD, END, END]
    for sid, following in zip(chain, chain[1:] + [END]):
        fat[sid] = following

    directory = bytearray(SECTOR)
    entries = [
        ("Root Entry", 5, FREE, 1, END, 0),
        ("Partitions", 1, 2, 3, 0, 0),
        ("BasicFileInfo", 2, FREE, FREE, 2, len(metadata)),
        ("0", 2, FREE, FREE, chain[0], len(stream)),
    ]
    for i, (name, kind, right, child, start, size) in enumerate(entries):
        at = i * 128
        name = (name + "\0").encode("utf-16le")
        directory[at:at + len(name)] = name
        struct.pack_into("<HBBIII", directory, at + 64,
                         len(name), kind, int(i != 2), FREE, right, child)
        struct.pack_into("<IQ", directory, at + 116, start, size)

    sectors = [struct.pack("<1024I", *fat), directory, metadata] + [None] * count
    stream = stream + rng.randbytes(count * SECTOR - len(stream))
    for i, sid in enumerate(chain):
        sectors[sid] = stream[i * SECTOR:(i + 1) * SECTOR]
    return bytes(header) + b"".join(sectors), chain


def page_bytes(data, size):
    """Test-only ECC boundary using a SHA-256 trailer."""
    return data + bytes(size - len(data) - CHECKSUM) + hashlib.sha256(data).digest()


def encode_member(raw, header, target):
    # The fixtures use stored deflate for exact-fit, level 9 for shift.
    comp = zlib.compressobj(9 if target is None else 0, wbits=-15)
    body = comp.compress(raw) + comp.flush()
    if target is not None and len(body) != target:
        raise ValueError("stored deflate does not fit")
    return header + body + struct.pack("<II", zlib.crc32(raw), len(raw))


def record(eid, value, padding):
    body = struct.pack("<Hii", 37, PID, value) + padding
    return struct.pack("<IIII", 0, eid, zlib.adler32(body), len(body)) + body


class SyntheticDecoder:
    def record(self, window, start, short):
        if short:
            raise ValueError("long records only")
        _, eid, _, length, tag, pid, value = RECORD.unpack_from(window, start)
        if tag != 37 or pid != PID:
            raise ValueError("unknown synthetic record")
        self.log = [
            (0, "ParamValueInt.m_paramId", start + 18, start + 22, pid),
            (0, "ParamValueInt.m_value", start + 22, start + 26, value),
        ]
        return {"fields": {"m_id": eid}, "short": False}, start + 16 + length


@pytest.fixture
def boundaries(monkeypatch):
    olefile = pytest.importorskip("olefile")
    pytest.importorskip("numpy")

    def context(path):
        ole = olefile.OleFileIO(path)
        parts = ["/".join(parts) for parts in ole.listdir() if parts[0] == "Partitions"]
        return SimpleNamespace(path=path, o=ole, parts=parts, W=4, hs=16,
                               IDF="<I", dec=SyntheticDecoder(), etags={37})

    edit = ModuleType("rvtballet.edit")
    edit.EditError = type("EditError", (Exception,), {})
    edit.validate_op = dict
    edit._eid_val = int
    edit._check_wall_height_pid = lambda *_: None
    edit._value_entry = lambda log, kind, entry: log[log.index(entry) + 1]

    ecc = ModuleType("ecc")
    ecc.data_capacity = lambda size: size - CHECKSUM
    ecc.parity = page_bytes

    def check_page(page):
        size = CAPACITY if len(page) == PAGE else len(page) - CHECKSUM
        return page == page_bytes(page[:size], len(page))

    ecc.check = check_page
    writer = ModuleType("rvtw")
    writer.gz_member = encode_member
    for module in (edit, ecc, writer):
        monkeypatch.setitem(sys.modules, module.__name__, module)
    monkeypatch.setattr(sys.modules["rvtballet"], "edit", edit, raising=False)
    monkeypatch.setattr(segedit, "Ctx", context)
    monkeypatch.setattr(segedit, "_paths", lambda: None)
    monkeypatch.setattr(segedit, "_SCAN", {})
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setenv("RVTBALLET_EDIT_BACKEND", "rvtedit")
    return ecc


@dataclass
class Sample:
    source: Path
    original: bytes
    stream_size: int
    chain: list
    ops: list
    expected_raws: list
    input_members: list
    frames: list
    suffix: bytes


def make_sample(tmp_path, seed, noop=False):
    rng = random.Random(seed)
    # The first edited member starts just before the page boundary and
    # straddles it in fit mode. The second edited member is on the tail page.
    lead = rng.randbytes(CAPACITY - 150 - rng.randrange(60))
    raws = [lead]
    expected = [lead]
    ops = []
    for base in (0x10000000, 0x50000000):
        eid = base + rng.randrange(1 << 24)
        before = rng.randrange(-1000000, 1000000)
        after = before if noop else before + rng.randrange(1, 1000000)
        padding = rng.randbytes(130) + bytes(rng.randrange(190, 260))
        link = struct.pack("<I", 10 + len(padding))
        raws.append(record(eid, before, padding) + link)
        expected.append(record(eid, after, padding) + link)
        ops.append(dict(op="set_num", eid=eid, kind="Int", pid=PID, value=after))
    suffix_raw = rng.randbytes(rng.randrange(40, 180))
    raws.append(suffix_raw)
    expected.append(suffix_raw)
    suffix = b"RAW!" + rng.randbytes(23)

    members = []
    frames = []
    payload = bytearray()
    for k, raw in enumerate(raws):
        body = zlib.compress(raw, level=0, wbits=-15)
        member = GZIP_HEADER + body + struct.pack("<II", zlib.crc32(raw), len(raw))
        members.append(member)
        before = bytearray(rng.randbytes(44 if k == 0 else 24))
        after = bytearray(rng.randbytes(8))
        count = int(k in (1, 2))
        struct.pack_into("<III", before, len(before) - 20,
                         count, len(member) + 8, len(raw) - 16 * count)
        struct.pack_into("<I", after, 2, len(member) + 8)
        frames.append((bytes(before), bytes(after)))
        payload += before + member + after
    payload += suffix
    payload += bytes(CAPACITY + TAIL_PAGE - CHECKSUM - len(payload))
    stream = page_bytes(payload[:CAPACITY], PAGE) + page_bytes(payload[CAPACITY:], TAIL_PAGE)
    original, chain = cfb(stream, rng)
    source = tmp_path / "source.synthetic"
    source.write_bytes(original)
    return Sample(source, original, len(stream), chain, ops, expected, members, frames, suffix)


def run_save(sample, dest, mode):
    stable.cfb_check(sample.source)
    return segedit.apply_ops(str(sample.source), str(dest), sample.ops, mode=mode, workers=1)


def check_output(sample, dest, mode):
    """Check stored bytes using the fixture's chain and the gzip decoder."""
    stable.cfb_check(dest)
    output = dest.read_bytes()
    assert len(output) == len(sample.original)
    # Include stream-sector slack in the byte-for-byte comparison.
    restored = bytearray(output)
    stream = bytearray()
    for sid in sample.chain:
        at = (sid + 1) * SECTOR
        n = min(SECTOR, sample.stream_size - len(stream))
        stream += output[at:at + n]
        restored[at:at + n] = sample.original[at:at + n]
    assert restored == sample.original

    payload = bytearray()
    for page, size in ((stream[:PAGE], CAPACITY), (stream[PAGE:], TAIL_PAGE - CHECKSUM)):
        data = page[:size]
        assert page[size:-CHECKSUM] == bytes(len(page) - size - CHECKSUM)
        assert page[-CHECKSUM:] == hashlib.sha256(data).digest()
        payload += data

    assert gzcheck.member_report(payload, start=44) == (4, [], None)
    cursor = 0
    compressed_delta = 0
    for k, (original, raw, (before, after)) in enumerate(
            zip(sample.input_members, sample.expected_raws, sample.frames)):
        start = cursor + len(before)
        decoder = zlib.decompressobj(31)
        assert decoder.decompress(payload[start:]) == raw
        assert decoder.eof
        end = len(payload) - len(decoder.unused_data)
        if k in (0, 3) or mode == "unchanged":
            assert payload[start:end] == original
        compressed_delta += end - start - len(original)
        if mode != "shift":
            assert end - start == len(original)
        new_length = struct.pack("<I", end - start + 8)
        assert payload[cursor:start] == before[:-16] + new_length + before[-12:]
        assert payload[end:end + 8] == after[:2] + new_length + after[6:]
        cursor = end + 8
    assert payload[cursor:cursor + len(sample.suffix)] == sample.suffix
    assert payload[cursor + len(sample.suffix):] == bytes(
        len(payload) - cursor - len(sample.suffix))
    return compressed_delta


@pytest.mark.parametrize("seed", range(15700, 15800))
def test_seeded_save_as(tmp_path, boundaries, seed):
    sample = make_sample(tmp_path, seed)
    dest = tmp_path / "output.synthetic"
    ops_before = copy.deepcopy(sample.ops)
    mode = "fit" if seed % 2 == 0 else "shift"

    report = run_save(sample, dest, mode)

    assert report["mode"] == mode
    assert report["pages"] == [0, 1]
    assert report["dirty"] == [1, 2]
    assert report["members_total"] == 4
    assert report["delta"] == check_output(sample, dest, mode)
    assert report["verify"]["readback"] == [
        (op["eid"], "num", op["value"]) for op in sample.ops]
    assert sample.source.read_bytes() == sample.original
    assert sample.ops == ops_before
    assert set(tmp_path.iterdir()) == {sample.source, dest}


def test_page_checker_exception_leaves_no_partial_save(tmp_path, boundaries, monkeypatch):
    sample = make_sample(tmp_path, 15700)
    dest = tmp_path / "output.synthetic"
    original = sample.source.read_bytes()
    ops_before = copy.deepcopy(sample.ops)
    check = boundaries.check
    checked = []

    def fail_on_second_page(page):
        temporary, = set(tmp_path.iterdir()) - {sample.source}
        assert temporary != dest
        assert temporary.read_bytes() != original
        assert not dest.exists()
        assert check(page)
        checked.append(len(page))
        if len(checked) == 2:
            raise RuntimeError("injected ECC readback failure")
        return True

    monkeypatch.setattr(boundaries, "check", fail_on_second_page)
    with pytest.raises(segedit.Refused, match="injected ECC readback failure"):
        run_save(sample, dest, "shift")

    assert checked == [PAGE, TAIL_PAGE]
    assert set(tmp_path.iterdir()) == {sample.source}
    assert sample.source.read_bytes() == original
    assert sample.ops == ops_before


@pytest.mark.xfail(strict=True, raises=IndexError,
                   reason="all-no-op fit save indexes the empty patch list")
def test_fit_noop_saves_identical_copy(tmp_path, boundaries):
    sample = make_sample(tmp_path, 15700, noop=True)
    dest = tmp_path / "output.synthetic"

    try:
        run_save(sample, dest, "fit")
    finally:
        assert sample.source.read_bytes() == sample.original
    check_output(sample, dest, "unchanged")
    assert dest.read_bytes() == sample.original
