"""Seeded malformed-input probes for the segment editor."""
from contextlib import contextmanager
import hashlib
import io
import os
from pathlib import Path
import random
import signal
import struct
import sys
from types import ModuleType, SimpleNamespace as NS
import zlib

import pytest

from rvtballet import segedit as seg


class CallTimeout(BaseException):
    """Keep the alarm outside segedit's broad Exception handlers."""


@contextmanager
def deadline():
    def expired(signum, frame):
        raise CallTimeout("segedit call exceeded two seconds")

    old_handler = signal.signal(signal.SIGALRM, expired)
    old_timer = signal.setitimer(signal.ITIMER_REAL, 2)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, *old_timer)
        signal.signal(signal.SIGALRM, old_handler)


def cases():
    rng = random.Random(3030)
    word = "".join(chr(rng.choice((0xE9, 0x3A9, 0x1F642))) for _ in range(12))
    return {
        "none": None, "empty-text": "", "empty-bytes": b"", "empty-list": [],
        "mapping": {"bad": None}, "negative": -rng.randrange(2, 32),
        "huge": 1 << 200, "nan": float("nan"), "text": word,
        "bytes": word.encode(), "long": word * 1024,
        "embedded-nul": "a\x00b",
    }


@pytest.fixture
def model(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(seg, "_paths", lambda: None)
    monkeypatch.setattr(seg, "_SCAN", {})
    monkeypatch.setenv("SEGEDIT_CLEAN_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("RVTBALLET_EDIT_BACKEND", "rvtedit")
    monkeypatch.setenv("RVTBALLET_ALLOW_OVERWRITE", "0")
    monkeypatch.setenv("RVTBALLET_SEGEDIT", "1")

    def module(name, **attributes):
        stub = ModuleType(name)
        vars(stub).update(attributes)
        monkeypatch.setitem(sys.modules, name, stub)
        if name.startswith("rvtballet."):
            monkeypatch.setattr(sys.modules["rvtballet"], name.split(".")[1],
                                stub, raising=False)
        return stub

    rng = random.Random(3031)
    raw = rng.randbytes(64)
    compressor = zlib.compressobj(wbits=-15)
    gzip = (bytes.fromhex("1f8b080000000000000b") + compressor.compress(raw)
            + compressor.flush() + struct.pack("<II", zlib.crc32(raw), len(raw)))
    stored_len = len(gzip) + 8
    header = bytearray(44)
    struct.pack_into("<III", header, 24, 0, stored_len, len(raw))
    footer = bytearray(8)
    struct.pack_into("<I", footer, 2, stored_len)
    payload = bytes(header) + gzip + bytes(footer)
    source = str(tmp_path / "source.synthetic")
    dest = str(tmp_path / "output.synthetic")
    Path(source).write_bytes(rng.randbytes(512) + payload + rng.randbytes(512 - len(payload)))
    directory = NS(size=len(payload), isectStart=0)
    ole = NS(direntries=[directory], sectorsize=512, minisectorcutoff=0,
             fat=[-1], _find=lambda name: 0,
             listdir=lambda **kw: [["Partitions", "0"]])
    metadata = "Format: 2026\r\nWorksharing: Not enabled\r\n".encode("utf-16le")
    ole.openstream = lambda name: io.BytesIO(metadata)

    def open_container(path):
        # Exercise real path errors without letting an optional reader touch disk.
        with open(path, "rb"):
            return ole

    module("olefile", OleFileIO=open_container)
    module("ecc", data_capacity=lambda n: n, parity=lambda data, n: data,
           check=lambda data: True)
    module("rvtfmt", inflate_stream=lambda data: (None, data))
    module("fmt_parser", parse=lambda data: ({}, None))
    module("rvt_scan", id_size=lambda cls: 4)
    module("rvt_decode", Schema=lambda cls: NS(by={"ElementHeader": 1}),
           Dec=lambda *a, **k: NS(record=lambda *a: ({}, 0)))
    module("rvt_inventory", element_tags=lambda cls: set())
    module("rvt_es", load=lambda path: ({},))
    module("rvtw")
    module("rvtballet.elemindex", _ids=lambda container, width: [7])
    module("rvtballet.edit", EditError=type("EditError", (Exception,), {}),
           validate_op=lambda op: op, compose=list, _check_text=lambda text: None, _pid_for=lambda name: [-1],
           _eid_val=int, _value_entry=lambda log, kind, entry: log[1],
           _check_wall_height_pid=lambda *args: None,
           MOVE_VM_VERIFIED={"FamilyInstance"})
    module("rvtballet.save")
    # Disabled overwrite returns before using any savegate primitive.
    monkeypatch.setattr(seg, "_savegate", lambda: (None,) * 4)
    session = seg.Session(source, workers=1)
    part = session.sp
    part_readers = [part]

    def light(path, meta):
        reader = original_light(path, meta)
        part_readers.append(reader)
        return reader

    original_light = seg.SegPart.light
    monkeypatch.setattr(seg.SegPart, "light", staticmethod(light))
    ss = NS(edits=lambda mid: NS(ops=[]))
    yield NS(session=session, part=part, source=source, dest=dest, raw=raw,
             payload=payload, ss=ss)
    for reader in part_readers:
        reader.fp.close()


def probes(m, x):
    s, p = m.session, m.part
    return {
        "SegPart": lambda: seg.SegPart(x, p.name),
        "SegPart.light": lambda: seg.SegPart.light(x, p.meta()),
        "SegPart.stored": lambda: p.stored(x, 4),
        "SegPart.payload": lambda: p.payload(x, 4),
        "SegPart.page_len": lambda: p.page_len(x),
        "SegPart.page_cap": lambda: p.page_cap(x),
        "SegPart.member_raw": lambda: p.member_raw(x),
        "SegPart.frame_before": lambda: p.frame_before(x),
        "SegPart.frame_after": lambda: p.frame_after(x),
        "Joined": lambda: seg.Joined(p, x).raw(0),
        "Joined.raw": lambda: s.J.raw(x),
        "Joined.member_of": lambda: s.J.member_of(x),
        "Joined.get": lambda: s.J.get(x, 4),
        "occurrences": lambda: seg.occurrences(p, [x], workers=1),
        "occurrences_in": lambda: seg.occurrences_in(p, x, [], workers=1),
        "_scan_worker": lambda: seg._scan_worker(([0], [x])),
        "Ctx": lambda: seg.Ctx(x),
        "Session": lambda: seg.Session(x),
        "Session.member_hs": lambda: s.member_hs(x),
        "Session.ids_occ": lambda: s.ids_occ([x]),
        "_decode": lambda: s._decode(x, False),
        "Session.trace": lambda: s.trace(x),
        "Session.template": lambda: s.template(x),
        "Session.touch": lambda: s.touch(x, 4),
        "_replace": lambda: s._replace(1, 1, x),
        "_spans": lambda: s._spans(1, m.raw, x),
        "_modify": lambda: s._modify(0, 24, {"short": False}, x),
        "Session.set_string_pid": lambda: s.set_string_pid(x, -1, "ok"),
        "Session.set_num": lambda: s.set_num(x),
        "Session.resolve_pid": lambda: s.resolve_pid(x, "Comments"),
        "_guards_geom": lambda: s._guards_geom(7, x, "move"),
        "_apply_geom": lambda: s._apply_geom(7, x, m.raw, m.raw, m.raw),
        "Session.move": lambda: s.move(x, 1, 1),
        "Session.rotate": lambda: s.rotate(x, 1),
        "_frame_fields": lambda: s._frame_fields(0, x),
        "Session.build": lambda: s.build(x),
        "Session.new_stream_pages": lambda: list(s.new_stream_pages(x, 0)),
        "Session.write": lambda: s.write(x, mode="shift"),
        "_pwrite_stream": lambda: probe_pwrite(m, x),
        "clone_file": lambda: seg.clone_file(x, m.dest),
        "verify_output": lambda: seg.verify_output(s, x, [], 0, []),
        "partition_of": lambda: seg.partition_of(x, [7], 1),
        "_validated": lambda: seg._validated(x),
        "_apply": lambda: seg._apply(s, x),
        "_check_page_bytes": lambda: seg._check_page_bytes(p, p, x, set()),
        "apply_ops": lambda: seg.apply_ops(m.source, m.dest, x),
        "file_version": lambda: seg.file_version(x),
        "worksharing": lambda: seg.worksharing(x),
        "_sha256_file": lambda: seg._sha256_file(x),
        "group_and_option": lambda: seg.group_and_option(s, x),
        "clean_known": lambda: seg.clean_known(x),
        "clean_mark": lambda: seg.clean_mark(x, "synthetic"),
        "save_in_place": lambda: seg.save_in_place(m.source, x),
        "product_save": lambda: seg.product_save(m.ss, x, m.source, m.dest),
        "main": lambda: seg.main([x]),
    }


def probe_pwrite(m, x):
    # Only the output copy is exposed to the low-level writer.
    with open(m.dest, "w+b") as stream:
        return seg._pwrite_stream(stream.fileno(), m.part, x, m.raw)


# A path error can originate in the OS or path conversion. A numeric packing
# error comes from the fixed-width struct field, before searching any member.
BOUNDARY_ERRORS = {
    "SegPart": (OSError, ValueError, OverflowError, TypeError),
    "SegPart.light": (OSError, ValueError, OverflowError, TypeError),
    "Ctx": (OSError, ValueError, OverflowError, TypeError),
    "Session": (OSError, ValueError, OverflowError, TypeError),
    "clone_file": (OSError, ValueError, OverflowError, TypeError),
    "partition_of": (OSError, ValueError, OverflowError, TypeError),
    "file_version": (OSError, ValueError, OverflowError, TypeError),
    "worksharing": (OSError, ValueError, OverflowError, TypeError),
    "_sha256_file": (OSError, ValueError, OverflowError, TypeError),
    "clean_known": (TypeError,),
    "main": (SystemExit,),
    "Session.ids_occ": (struct.error,),
    "Session.trace": (struct.error,),
    "Session.template": (struct.error,),
    "Session.set_string_pid": (struct.error,),
    "Session.resolve_pid": (struct.error,),
    "Session.move": (struct.error,),
    "Session.rotate": (struct.error,),
    "_spans": (AssertionError,),
    "_decode": (struct.error,),
    "occurrences": (TypeError, ValueError, OverflowError),
    "_replace": (TypeError, ValueError, OverflowError),
    "_scan_worker": (TypeError, ValueError),
    "clean_mark": (OSError, ValueError, TypeError),
    "verify_output": (OSError, ValueError, OverflowError, TypeError),
    "Session.write": (TypeError, OverflowError),
}


PROBE_NAMES = (
    "SegPart SegPart.light SegPart.stored SegPart.payload SegPart.page_len "
    "SegPart.page_cap SegPart.member_raw SegPart.frame_before SegPart.frame_after "
    "Joined Joined.raw Joined.member_of Joined.get occurrences occurrences_in "
    "_scan_worker Ctx Session Session.member_hs Session.ids_occ _decode "
    "Session.trace Session.template Session.touch _replace _spans _modify "
    "Session.set_string_pid Session.set_num Session.resolve_pid _guards_geom "
    "_apply_geom Session.move Session.rotate _frame_fields Session.build "
    "Session.new_stream_pages Session.write _pwrite_stream clone_file "
    "verify_output partition_of _validated _apply _check_page_bytes apply_ops "
    "file_version worksharing _sha256_file group_and_option clean_known "
    "clean_mark save_in_place product_save main"
).split()


# Direct Python argument errors from the first operation on the argument.
# Downstream indexing, iteration over malformed entries, and writer errors
# have case-specific xfails below.
DIRECT_TYPE_CHECKS = set("""
SegPart.stored SegPart.payload SegPart.page_len SegPart.page_cap
SegPart.member_raw SegPart.frame_before SegPart.frame_after
Joined Joined.raw Joined.member_of Joined.get occurrences_in
Session.member_hs Session.ids_occ Session.trace Session.set_string_pid
Session.resolve_pid Session.touch _decode _spans _modify _guards_geom
_apply_geom _frame_fields _pwrite_stream group_and_option product_save
""".split())

EMPTY = {"empty-text", "empty-bytes", "empty-list"}
EXTREME_INDEX = {"negative", "huge"}
ALL = set(cases())
NONEMPTY_BAD_OPS = ALL - EMPTY
FINDINGS = [
    ("SegPart.member_raw SegPart.frame_before SegPart.frame_after",
     EXTREME_INDEX, IndexError, "member index leaks from member table"),
    ("occurrences_in", {"bytes"}, IndexError, "byte values become member indices"),
    ("_check_page_bytes", {"bytes"}, IndexError, "byte values become page indices"),
    ("_pwrite_stream", {"huge"}, IndexError, "offset exceeds sector chain"),
    ("Session.set_num _guards_geom _apply_geom", {"mapping"}, KeyError,
     "missing required fields leak through indexing"),
    ("Session.set_num", ALL - {"mapping"}, TypeError,
     "malformed numeric operation reaches mapping lookup"),
    ("Session.new_stream_pages", EMPTY, IndexError, "empty patches indexed"),
    ("Session.new_stream_pages", {"mapping"}, KeyError, "patch mapping indexed"),
    ("Session.new_stream_pages", ALL - EMPTY - {"mapping"}, TypeError,
     "malformed patches reach page generation"),
    ("Session.write", ALL - {"none", "empty-list", "mapping", "negative", "nan", "huge"},
     IndexError, "no edits leads to empty page patch list"),
    ("apply_ops", EMPTY, IndexError, "empty batch reaches writer"),
    ("_validated _apply apply_ops save_in_place", NONEMPTY_BAD_OPS, TypeError,
     "malformed operation batch reaches iteration or item lookup"),
    ("_check_page_bytes", NONEMPTY_BAD_OPS - {"bytes"}, TypeError,
     "malformed page list reaches verification arithmetic"),
    ("group_and_option", {"mapping", "text", "long", "embedded-nul"}, struct.error,
     "malformed element IDs reach record lookup"),
    ("main", {"mapping"}, KeyError, "argparse indexes a non-token as a sequence"),
    ("main", {"negative", "huge", "nan", "bytes"}, TypeError,
     "argparse indexes or compares a non-text token"),
]


def matrix():
    for name in PROBE_NAMES:
        for label in cases():
            marks = [
                pytest.mark.xfail(strict=True, raises=error, reason=reason)
                for names, labels, error, reason in FINDINGS
                if name in names.split() and label in labels
            ]
            yield pytest.param(name, label, marks=marks, id=f"{name}-{label}")


@pytest.mark.parametrize("name,label", list(matrix()))
def test_malformed_input(model, name, label):
    if name == "verify_output":
        pytest.importorskip("numpy")
    seg._SCAN["sp"] = model.part
    allowed = (seg.Refused,) + BOUNDARY_ERRORS.get(name, ())
    if name in DIRECT_TYPE_CHECKS:
        allowed += (TypeError,)
    if name == "Joined.raw":
        # NOTE: the existing Joined contract passes through member indexing.
        allowed += (IndexError,)
    before = Path(model.source).read_bytes()
    try:
        with deadline():
            try:
                probes(model, cases()[label])[name]()
            except allowed:
                pass
    finally:
        assert Path(model.source).read_bytes() == before
        assert not list(Path.cwd().glob("*.segpart*"))


def test_calls_without_scalar_arguments(model):
    part, session = model.part, model.session
    for call, expected in (
        (part.meta, {"name": part.name, "jlen": len(model.raw)}),
        (part.npages, 1),
        (session.year, 2026),
        (session.fit_allowed, True),
        (session.known_ids, {7}),
        (session.dirty_raws, {}),
        (lambda: len(session.J), len(model.raw)),
        (part._walk, None),
        (session._legacy_check, None),
        (seg._clean_dir, os.environ["SEGEDIT_CLEAN_DIR"]),
    ):
        with deadline():
            result = call()
        if call == part.meta:
            assert {key: result[key] for key in expected} == expected
        else:
            assert result == expected


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="negative stored offset reads sector padding")
def test_stored_rejects_negative_start(model):
    with deadline():
        try:
            got = model.part.stored(-4, 4)
        except seg.Refused:
            return
    assert got == b""


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="NaN is silently treated as an offset or page sentinel")
@pytest.mark.parametrize("method", ["stored", "payload", "page_len", "page_cap",
                                    "joined.get", "joined.member_of", "member_hs"])
def test_nan_offsets_are_refused(model, method):
    receiver, name = (model.session.J, method[7:]) if method.startswith("joined.") else (
        (model.session, method) if method == "member_hs" else (model.part, method))
    args = (float("nan"), 4) if name in {"stored", "payload", "get"} else (float("nan"),)
    with deadline():
        try:
            result = getattr(receiver, name)(*args)
        except (seg.Refused, ValueError):
            return
    raise AssertionError(f"{method} silently accepted NaN and returned {result!r}")


@pytest.mark.xfail(strict=True, raises=zlib.error,
                   reason="checked member leaks a raw deflate decoder error")
def test_invalid_deflate_is_refused(model):
    # BFINAL=1, BTYPE=3 is invalid regardless of the seeded compressed bytes.
    damaged = bytearray(model.payload)
    damaged[54] = (damaged[54] & 0xF8) | 7
    with open(model.source, "r+b") as stream:
        stream.seek(512)
        stream.write(damaged)
    with deadline(), pytest.raises(seg.Refused):
        model.part.member_raw(0)


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="unknown modes silently select the shift branch")
@pytest.mark.parametrize("label", cases())
def test_build_rejects_unknown_modes(model, label):
    with deadline():
        try:
            _, _, info = model.session.build(cases()[label])
        except (seg.Refused, ValueError):
            return
    assert info["mode"] in ("fit", "shift")


@pytest.mark.xfail(strict=True, raises=TypeError,
                   reason="write concatenates a text suffix to bytes or Path")
@pytest.mark.parametrize("convert", [os.fsencode, Path])
def test_write_pathlike_destination(model, monkeypatch, convert):
    # Supply a no-change build so the test reaches destination handling.
    monkeypatch.setattr(model.session, "build", lambda mode: ([], 0, {}))
    monkeypatch.setattr(model.session, "new_stream_pages", lambda *a: iter(()))
    with deadline():
        model.session.write(convert(model.dest), verify=False, fsync=False)
    assert Path(model.dest).read_bytes() == Path(model.source).read_bytes()


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="all-NaN origin passes the move tolerance comparison")
def test_verify_rejects_nan_move_readback(model, monkeypatch):
    pytest.importorskip("numpy")
    s = model.session
    name = "Trf.m_or"
    start = struct.pack("<3d", 1, 2, 3)
    s.expect = [(7, "move", (1, 1, 1), {"rec": start, "log": [(name, 0, 24, None)]})]
    s._built_mode = "shift"
    # Keep the actual verifier and sector comparison. Only substitute the
    # record decoder and the decoded origin bytes returned to readback.
    monkeypatch.setattr(seg.Session, "trace",
                        lambda *a: (0, {}, [(None, name, 0, 24, None)], 24))
    monkeypatch.setattr(seg.Joined, "get", lambda *a: struct.pack("<3d", *([float("nan")] * 3)))
    Path(model.dest).write_bytes(Path(model.source).read_bytes())
    with deadline():
        try:
            result = seg.verify_output(s, model.dest, [], 0, [])
        except seg.Refused:
            return
    assert not result["readback"]


def test_real_file_boundaries(model):
    raw = Path(model.source).read_bytes()
    with deadline():
        assert seg.clone_file(model.source, model.dest) in {"reflink", "copy_file_range", "copy"}
    with deadline():
        assert seg._sha256_file(model.dest) == hashlib.sha256(raw).hexdigest()
    with deadline():
        assert seg.file_version(os.fsencode(model.source)) == "2026"
    with deadline():
        assert seg.worksharing(Path(model.source)) == "Not enabled"
    digest = hashlib.sha256(raw).hexdigest()
    with deadline():
        seg.clean_mark(digest, "synthetic")
    with deadline():
        assert seg.clean_known(digest)
    assert Path(model.source).read_bytes() == Path(model.dest).read_bytes() == raw


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="negative stream offset overwrites sector padding")
def test_pwrite_rejects_negative_offset_before_modifying_file(model):
    original = Path(model.source).read_bytes()
    Path(model.dest).write_bytes(original)
    with open(model.dest, "r+b") as stream, deadline():
        try:
            seg._pwrite_stream(stream.fileno(), model.part, -1, model.raw[:1])
        except (seg.Refused, ValueError):
            pass
    assert Path(model.dest).read_bytes() == original


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="negative edit offset silently becomes member -1")
def test_dirty_raws_rejects_negative_edit_offset(model):
    session = model.session
    session.edits = [(-1, 1, model.raw[:1], "bad offset")]
    with deadline():
        try:
            result = session.dirty_raws()
        except seg.Refused:
            return
    assert all(0 <= key < len(session.sp.mem) for key in result)


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="path-shaped clean keys can record a false clean result")
def test_clean_mark_rejects_non_digest(model):
    key = "not-a-digest"
    with deadline():
        try:
            seg.clean_mark(key, "synthetic")
        except (seg.Refused, ValueError):
            return
    with deadline():
        assert not seg.clean_known(key)


def test_noop_product_hook_and_main(model, capsys, monkeypatch):
    with deadline():
        assert seg.product_save(model.ss, 7, model.source, model.dest) is None
    assert model.ss.segedit_fallback[7] == "op not handled by the segment writer"
    monkeypatch.setattr(sys, "argv", ["segedit", model.source])
    with deadline():
        assert seg.main(None) == 2
    assert "give exactly one" in capsys.readouterr().out
    assert not Path(model.dest).exists()


def test_member_and_walker_refuse_bad_checksums_and_frames(model):
    with deadline():
        assert model.part.member_raw(0) == model.raw
    damaged = bytearray(model.payload)
    damaged[-16] ^= 1  # First byte of gzip CRC, leaving header and ISIZE intact.
    with open(model.source, "r+b") as stream:
        stream.seek(512)
        stream.write(damaged)
    with deadline(), pytest.raises(seg.Refused, match="CRC/ISIZE"):
        model.part.member_raw(0)
    damaged[-6] ^= 1  # First byte of the trailing stored-length field.
    with open(model.source, "r+b") as stream:
        stream.seek(512)
        stream.write(damaged)
    with deadline(), pytest.raises(seg.Refused, match="footer"):
        model.part._walk()


def test_single_partition_fast_path_skips_id_validation(model):
    # NOTE: the documented single-partition shortcut skips record lookup.
    for value in cases().values():
        with deadline():
            assert seg.partition_of(model.source, value, workers=1) == model.part.name


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="same-length text is accepted as member raw bytes")
def test_frame_fields_rejects_same_length_text(model):
    with deadline():
        try:
            result = model.session._frame_fields(0, model.raw.decode("latin-1"))
        except (seg.Refused, TypeError):
            return
    raise AssertionError(f"accepted text as raw bytes and returned {result!r}")
