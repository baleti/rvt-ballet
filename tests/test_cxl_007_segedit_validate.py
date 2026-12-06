"""Bounds checks on a seeded, two-member synthetic segment stream."""

from contextlib import contextmanager
import random
import re
import struct
import sys
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock
import zlib

import pytest

from rvtballet import segedit


U32 = 2**32
I64 = 2**63
RAW_SIZE = 40
JOINED_SIZE = 2 * RAW_SIZE


class MissingRefusal(AssertionError):
    """The call returned or raised without diagnosing its invalid argument."""


def gap(reason):
    return pytest.mark.xfail(strict=True, raises=MissingRefusal, reason=reason)


def refuses(call, message, errors=(segedit.Refused,)):
    try:
        result = call()
    except errors as exc:
        if re.search(message, str(exc), re.IGNORECASE):
            return
        raise MissingRefusal(f"Unclear diagnostic: {exc}") from exc
    except (IndexError, KeyError, AssertionError) as exc:
        raise MissingRefusal(f"Incidental {type(exc).__name__}: {exc}") from exc
    raise MissingRefusal(f"Returned {repr(result)[:140]}")


@pytest.fixture
def model(tmp_path, monkeypatch):
    rng = random.Random(7007)
    raws = [rng.randbytes(RAW_SIZE) for _ in range(2)]
    payload = bytearray()
    for k, raw in enumerate(raws):
        frame = bytearray(rng.randbytes(44 if k == 0 else 24))
        gzip = bytes.fromhex("1f8b080000000000000b")
        compressor = zlib.compressobj(wbits=-15)
        gzip += compressor.compress(raw) + compressor.flush()
        gzip += struct.pack("<II", zlib.crc32(raw), len(raw))
        stored_len = len(gzip) + 8
        struct.pack_into("<III", frame, 24 if k == 0 else 4, 0, stored_len, len(raw))
        footer = bytearray(rng.randbytes(8))
        struct.pack_into("<I", footer, 2, stored_len)
        payload.extend(frame + gzip + footer)

    source = tmp_path / "source.synthetic"
    ss = 512
    source.write_bytes(rng.randbytes(ss) + payload)
    part = segedit.SegPart.light(source, dict(
        name="Partitions/0", size=len(payload), plen=len(payload), ss=ss,
        chain=[0], full=0, N_last=len(payload), cap_last=len(payload),
    ))
    part._walk()
    assert [part.member_raw(k) for k in range(2)] == raws
    replacement = rng.randbytes(1)
    session = segedit.Session.__new__(segedit.Session)
    session.ctx = SimpleNamespace(path=source, IDF="<I", W=4, hs=16,
                                  etags=set(), sch=SimpleNamespace(by={}))
    session.sp = part
    session.J = segedit.Joined(part)
    session.pn = part.name
    session.workers = 1
    session.firstrec = 1
    session.touched = set()
    session.edits = []
    session.occ = {}
    session.expect = []
    monkeypatch.setattr(segedit, "_SCAN", {})
    monkeypatch.setattr(segedit, "_paths", lambda: None)
    before = sorted(tmp_path.iterdir())
    original = source.read_bytes()
    try:
        yield SimpleNamespace(part=part, session=session, data=bytes(payload),
                              raws=raws, replacement=replacement, source=source,
                              dest=str(tmp_path / "output.synthetic"))
    finally:
        worker = segedit._SCAN.get("sp")
        if worker is not None:
            worker.fp.close()
        part.fp.close()
        assert sorted(tmp_path.iterdir()) == before
        assert source.read_bytes() == original


@pytest.mark.parametrize("method", ["stored", "payload"])
@pytest.mark.parametrize("shape,value", [
    ("offset", -1), ("offset", 1), ("offset", 25),
    ("offset", U32), ("offset", I64), ("length", -1), ("length", 1),
    ("length", 25), ("length", U32), ("length", I64),
])
@gap("SegPart read silently clips invalid ranges or reads outside the stream")
def test_raw_stream_bounds(model, method, shape, value):
    end = len(model.data)
    if shape == "offset":
        args = (value if value < 0 or value >= U32 else end + value, 1)
    else:
        args = (end - 1, value + 1 if 0 < value < U32 else value)
    refuses(lambda: getattr(model.part, method)(*args), "offset|length|range|bounds")


@pytest.mark.parametrize("method", ["page_cap", "page_len"])
@pytest.mark.parametrize("index", [-1, 1, 9, U32, I64])
@gap("Page accessors return the last page's dimensions for an invalid page")
def test_page_index(model, method, index):
    refuses(lambda: getattr(model.part, method)(index), "page|index|bounds")


INDEX_CASES = [
    pytest.param(-1, marks=gap("Negative member index aliases the last member")),
    2, 9, U32, I64,
]


@pytest.mark.parametrize("method", ["member_raw", "frame_before", "frame_after", "scan"])
@pytest.mark.parametrize("index", INDEX_CASES)
def test_member_index(model, method, index):
    if method == "scan":
        call = lambda: segedit.occurrences_in(
            model.part, [0, index], [model.replacement], workers=1)
    else:
        call = lambda: getattr(model.part, method)(index)
    refuses(call, "member|index|range", (segedit.Refused, IndexError))


@pytest.mark.parametrize("offset,length", [
    (JOINED_SIZE + 1, 1), (JOINED_SIZE + 20, 1), (U32, 1), (I64, 1),
    (JOINED_SIZE - 1, 2), (1, U32), (1, I64),
    (JOINED_SIZE, 2),
])
def test_joined_clips_ranges(model, offset, length):
    # NOTE: Joined.get is a slice-like reader and clips at EOF.
    assert model.session.J.get(offset, length) == b"".join(model.raws)[offset:offset + length]


@pytest.mark.parametrize("offset", [JOINED_SIZE + 1, U32, I64])
def test_joined_member_of_uses_end_sentinel(model, offset):
    # NOTE: member_of returns the end sentinel for every offset past EOF.
    assert model.session.J.member_of(offset) == len(model.raws)


@pytest.mark.parametrize("index", [9, U32, I64])
def test_joined_raw_rejects_large_indexes(model, index):
    refuses(lambda: model.session.J.raw(index), "index.*(?:range|integer)", (IndexError, segedit.Refused))


@pytest.mark.parametrize("index", [-1, 2, 9, U32, I64])
@gap("member_hs classifies invalid member indexes without checking bounds")
def test_member_header_size_index(model, index):
    refuses(lambda: model.session.member_hs(index), "member|index|bounds")


@pytest.mark.parametrize("offset,length", [
    (-1, 1), (1, -1), (JOINED_SIZE - 1, 2), (JOINED_SIZE + 1, 1),
    (JOINED_SIZE + 20, 1), (U32, 1), (I64, 1), (1, U32), (1, I64),
    (JOINED_SIZE, 2),
])
@gap("Session.touch silently accepts invalid ranges and can record invalid members")
def test_touch_bounds(model, offset, length):
    refuses(lambda: model.session.touch(offset, length), "offset|length|range|bounds")
    assert not model.session.touched


BAD_EDITS = [
    pytest.param([(2, RAW_SIZE)], "crosses.*member", id="swapped-valid-offset-length"),
    pytest.param([(RAW_SIZE - 1, 2)], "crosses.*member", id="cross-member-by-one"),
    pytest.param([(JOINED_SIZE - 1, 3)], "crosses.*member", id="end-overrun"),
    pytest.param([(1, U32)], "crosses.*member", id="length-u32"),
    pytest.param([(1, I64)], "crosses.*member", id="length-i64"),
    pytest.param([(4, 3), (3, 2)], "overlapping edits", id="overlap-reversed-order"),
    pytest.param([(-1, 1)], "offset|bounds", id="negative-offset",
                 marks=gap("Negative edit offsets can select the last member")),
    pytest.param([(3, -1)], "length|bounds", id="negative-length",
                 marks=gap("Negative old length is interpreted as a Python slice")),
    *[
        pytest.param([(offset, length)], "offset|bounds", id=label,
                     marks=gap("Out-of-range edit offset causes an incidental IndexError"))
        for offset, length, label in [
            (JOINED_SIZE, 2, "offset-at-end"),
            (JOINED_SIZE + 1, 1, "past-end-by-one"),
            (JOINED_SIZE + 20, 1, "beyond-end"),
            (U32, 1, "offset-u32"), (I64, 1, "offset-i64"),
        ]
    ],
]


@contextmanager
def before_clone(monkeypatch):
    clone = Mock(side_effect=AssertionError("clone reached for invalid input"))
    monkeypatch.setattr(segedit, "clone_file", clone)
    try:
        yield
    finally:
        clone.assert_not_called()


@pytest.mark.parametrize("spans,message", BAD_EDITS)
@pytest.mark.parametrize("method", ["dirty_raws", "build", "write"])
def test_edit_validation(model, monkeypatch, spans, message, method):
    # build imports rvtw before validating spans. Compression is downstream
    # of validation and must be unreachable for these inputs.
    rvtw = ModuleType("rvtw")
    rvtw.gz_member = Mock(side_effect=AssertionError("compression reached"))
    monkeypatch.setitem(sys.modules, "rvtw", rvtw)
    session = model.session
    session.edits = [(off, count, model.replacement, "synthetic") for off, count in spans]
    calls = {
        "dirty_raws": session.dirty_raws,
        "build": lambda: session.build("shift"),
        "write": lambda: session.write(model.dest, mode="shift"),
    }
    with before_clone(monkeypatch):
        refuses(calls[method], message)


def test_disjoint_edits_may_be_supplied_in_reverse_order(model):
    session = model.session
    b = model.replacement
    session.edits = [(8, 1, b, "later"), (3, 1, b, "earlier")]
    raw = model.raws[0]
    assert session.dirty_raws() == {0: raw[:3] + b + raw[4:8] + b + raw[9:]}


BAD_IDS = [-1, 8, 1000, U32, I64]


@pytest.mark.parametrize("eid", BAD_IDS)
@pytest.mark.parametrize("method", [
    "trace", "template", "move", "rotate", "group", "apply", "in-place", "cli",
    "set_string_pid", "set_num", "resolve_pid",
])
def test_missing_element_refuses_before_write(model, monkeypatch, capsys, eid, method):
    session = model.session
    # A source-only session with an empty element schema. The real scans
    # still process the seeded gzip members for representable IDs.
    ctx = SimpleNamespace(parts=[session.pn])
    monkeypatch.setattr(segedit, "Ctx", lambda path: ctx)
    monkeypatch.setattr(segedit, "Session", lambda *args, **kwargs: session)
    if method in {"set_string_pid", "set_num", "resolve_pid"}:
        pytest.importorskip("rvtballet.edit")
        monkeypatch.setattr(sys, "path", list(sys.path))

    # The absent product validator is a separate boundary. Forward the
    # operations unchanged to isolate the segment writer's own validation.
    monkeypatch.setattr(segedit, "_validated", lambda ops: ops)
    monkeypatch.setenv("RVTBALLET_ALLOW_OVERWRITE", "1")
    monkeypatch.setenv("RVTBALLET_ALLOW_GROUP_EDIT", "1")
    monkeypatch.delenv("SEGEDIT_FULL_SOURCE_CHECK", raising=False)
    monkeypatch.setattr(segedit, "clean_known", lambda sha: True)
    monkeypatch.setattr(segedit, "file_version", lambda path: "2026")
    monkeypatch.setattr(segedit, "worksharing", lambda path: "Not enabled")
    core = SimpleNamespace(Config=SimpleNamespace, gate_open=lambda *args: True)
    guard = SimpleNamespace(
        Fingerprint=lambda size, mtime, sha: SimpleNamespace(sha256=sha),
    )
    monkeypatch.setattr(segedit, "_savegate", lambda: (core, guard, None, None))
    ops = [dict(op="move", eid=eid, dx=1, dy=2)]
    calls = {
        "trace": lambda: session.trace(eid),
        "template": lambda: session.template(eid),
        "move": lambda: session.move(eid, 1, 2),
        "rotate": lambda: session.rotate(eid, 45),
        "group": lambda: segedit.group_and_option(session, [eid]),
        "apply": lambda: segedit.apply_ops(model.source, model.dest, ops),
        "in-place": lambda: segedit.save_in_place(model.source, ops),
        "cli": lambda: segedit.main([
            str(model.source), "-o", model.dest, "--move", str(eid), "1", "2", "0",
        ]),
        "set_string_pid": lambda: session.set_string_pid(eid, -1, "synthetic"),
        "set_num": lambda: session.set_num(dict(ops[0], kind="Int", pid=-1, value=1)),
        "resolve_pid": lambda: session.resolve_pid(eid, "Comments"),
    }
    with before_clone(monkeypatch):
        if method == "cli" and 0 <= eid < U32:
            assert calls[method]() == 2
            assert f"REFUSED: element {eid}: no decodable record" in capsys.readouterr().out
        elif 0 <= eid < U32:
            refuses(calls[method], f"element {eid}: no decodable record")
        else:
            refuses(calls[method], "out of range|requires|argument", (segedit.Refused, struct.error))


@pytest.mark.parametrize("eid", [-1, U32, I64])
def test_ids_occ_rejects_unrepresentable_id(model, eid):
    refuses(lambda: model.session.ids_occ([8, eid]), "out of range|requires|argument",
            (segedit.Refused, struct.error))
    assert model.session.occ == {}
    assert segedit._SCAN == {}


@pytest.mark.parametrize("eid", [8, 1000, U32, I64])
def test_ids_occ_reports_absent_representable_id(model, eid):
    model.session.ctx.IDF = "<Q"
    # NOTE: Both 2**32 and 2**63 are representable in the unsigned 64-bit format.
    assert model.session.ids_occ([eid]) == {eid: []}


@pytest.mark.parametrize("eids", [[-1], [8], [1000], [U32], [I64], [8, 8]])
def test_single_partition_shortcut(model, monkeypatch, eids):
    # NOTE: The single-partition shortcut skips the element search.
    monkeypatch.setattr(segedit, "Ctx", lambda path: SimpleNamespace(parts=["Partitions/0"]))
    assert segedit.partition_of(model.source, eids) == "Partitions/0"


@pytest.mark.parametrize("case", [
    "negative-offset", "negative-length", "overlap",
    "overrun", "past-end", "offset-u32", "offset-i64", "length-u32", "length-i64",
])
@gap("new_stream_pages lacks explicit patch offset, length and overlap checks")
def test_payload_patch_validation(model, monkeypatch, case):
    # The synthetic page has no ECC trailer. The parity boundary returns the
    # payload unchanged so the real page mapper can be exercised offline.
    ecc = ModuleType("ecc")
    ecc.parity = lambda data, stored_size: data
    monkeypatch.setitem(sys.modules, "ecc", ecc)
    end = model.part.plen
    spans = {
        "negative-offset": [(-1, 1)],
        "negative-length": [(2, -1)],
        "overlap": [(4, 2), (3, 2)],
        "overrun": [(end - 1, 2)],
        "past-end": [(end + 1, 1)],
        "offset-u32": [(U32, 1)],
        "offset-i64": [(I64, 1)],
        "length-u32": [(2, U32)],
        "length-i64": [(2, I64)],
    }[case]
    patches = [(off, length, model.replacement) for off, length in spans]
    delta = sum(len(data) - length for _, length, data in patches)
    refuses(lambda: list(model.session.new_stream_pages(patches, delta)),
            "offset|length|overlap|bounds|range")


def test_payload_growth_refuses_without_zero_pad(model, monkeypatch):
    monkeypatch.setitem(sys.modules, "ecc", ModuleType("ecc"))
    assert model.data[-1] != 0
    refuses(lambda: list(model.session.new_stream_pages([(1, 0, model.replacement)], 1)),
            "payload grows.*no zero pad")


@pytest.mark.parametrize("eid", BAD_IDS)
def test_multiple_partitions_validate_element_ids(model, monkeypatch, eid):
    monkeypatch.setattr(segedit, "Ctx", lambda path: SimpleNamespace(
        parts=["Partitions/0", "Partitions/1"],
    ))
    monkeypatch.setattr(segedit, "Session", lambda *args, **kwargs: model.session)
    if 0 <= eid < U32:
        refuses(lambda: segedit.partition_of(model.source, [eid, eid]),
                f"element {eid} has decodable records in 0 partitions")
    else:
        refuses(lambda: segedit.partition_of(model.source, [eid]),
                "out of range|requires|argument", (segedit.Refused, struct.error))


@pytest.mark.parametrize("page", [-1, 1, 9, U32, I64])
@gap("verify_output uses invalid page numbers as sector indexes before validation")
def test_verify_output_rejects_invalid_page_before_readback(model, monkeypatch, page):
    pytest.importorskip("numpy")
    monkeypatch.setitem(sys.modules, "ecc", ModuleType("ecc"))
    open_part = Mock(side_effect=AssertionError("output segment reader reached"))
    monkeypatch.setattr(segedit, "SegPart", open_part)
    # Read the source as its own verification candidate. The function should
    # diagnose the page index before creating the independent segment reader.
    refuses(lambda: segedit.verify_output(model.session, model.source, [], 0, [page]),
            "page.*(?:index|range|bounds)|invalid page")


@pytest.mark.parametrize("eid", BAD_IDS)
def test_product_save_invalid_element(model, monkeypatch, eid):
    monkeypatch.setenv("RVTBALLET_SEGEDIT", "1")
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(segedit, "_validated", lambda ops: ops)
    monkeypatch.setattr(segedit, "Ctx", lambda path: SimpleNamespace(parts=[model.session.pn]))
    monkeypatch.setattr(segedit, "Session", lambda *args, **kwargs: model.session)
    package = sys.modules["rvtballet"]
    for name, attrs in {
        "edit": {"compose": lambda ops: ops},
        "save": {"_cloud_gate": lambda *args: None, "check_dest": lambda *args: None},
    }.items():
        module = ModuleType(f"rvtballet.{name}")
        module.__dict__.update(attrs)
        monkeypatch.setitem(sys.modules, module.__name__, module)
        monkeypatch.setattr(package, name, module, raising=False)
    ops = [dict(op="move", eid=eid, dx=1, dy=2)]
    product = SimpleNamespace(edits=lambda mid: SimpleNamespace(ops=ops))
    with before_clone(monkeypatch):
        if 0 <= eid < U32:
            # NOTE: The product hook records Refused and returns its fallback
            # sentinel instead of propagating the exception.
            assert segedit.product_save(product, "model", model.source, model.dest) is None
            assert f"element {eid}: no decodable record" in product.segedit_fallback["model"]
        else:
            refuses(lambda: segedit.product_save(product, "model", model.source, model.dest),
                    "out of range|requires|argument", (segedit.Refused, struct.error))


def test_write_removes_partial_clone_after_os_error(model, monkeypatch, tmp_path):
    session = model.session
    monkeypatch.setattr(session, "build", lambda mode: ([], 0, {}))
    monkeypatch.setattr(session, "new_stream_pages", lambda patches, delta: iter(()))
    created = []

    def partial_clone(src, dst):
        path = tmp_path / dst
        path.write_bytes(model.replacement)
        created.append(path)
        raise OSError("synthetic interrupted copy")

    monkeypatch.setattr(segedit, "clone_file", partial_clone)
    refuses(lambda: session.write(model.dest), "synthetic interrupted copy", (OSError,))
    assert len(created) == 1
    assert not created[0].exists()
