"""Seeded round trips through the rvtfile readers and projections."""

from copy import deepcopy
from datetime import datetime, timezone
import io
import random
import string
import struct
import sys
from types import SimpleNamespace
from xml.sax.saxutils import escape
import zipfile
import zlib

import pytest

from rvtballet import rvtfile as rv


CASES = 300
SIZES = (0, 1, 2, 3, 29, 30, 31, 63, 64, 65)
TEXT_SIZES = (*SIZES, 255, 256, 511, 512, 4095, 4096, 4097)
HISTORY = "Global/DocumentIncrementTable"
PROJECT_TAGS = (
    "title", "BuildingName", "OrganizationName", "OrganizationDescription",
    "Author", "ProjectNumber", "ProjectName", "ProjectIssueDate",
    "ProjectStatus", "ClientName", "Address",
)


def cases(seed):
    for index in range(CASES):
        yield index, random.Random(seed + index)


def size_at(index, rng, boundaries):
    if index < len(boundaries):
        return boundaries[index]
    return rng.randrange(80)


def random_text(rng, size, alphabet):
    return "".join(rng.choices(alphabet, k=size))


class MemoryContainer:
    def __init__(self, streams):
        self.streams = streams

    def openstream(self, name):
        assert self.streams[name] is not None, name
        return io.BytesIO(self.streams[name])

    def listdir(self, *, streams):
        assert streams
        return [name.split("/") for name in self.streams]


def basic_stream(fields, separator="\n", padding=""):
    text = separator.join(f"{padding}{k}{padding}:{padding}{v}{padding}"
                          for k, v in fields.items())
    return text.encode("utf-16le")


def project_stream(fields, swap_case=False):
    tags = []
    for key, value in fields.items():
        tag = key.swapcase() if swap_case else key
        tags.append(f"<{tag}> {value} </{tag}>")
    xml = ("<ProjectInformation>" + "".join(tags) + "</ProjectInformation>")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        member = zipfile.ZipInfo("project.xml")
        archive.writestr(member, xml.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
    return buffer.getvalue()


def read_basic(data):
    return rv.basic_info(MemoryContainer({"BasicFileInfo": data}))


def read_project(data):
    return rv.project_information(
        MemoryContainer({"ProjectInformation": data}), ["ProjectInformation"]
    )


def test_basic_info_format_parse_fixed_point():
    for index, rng in cases(218100):
        count = size_at(index, rng, SIZES)
        payload = random_text(rng, size_at(max(0, index - 1), rng, TEXT_SIZES),
                              string.ascii_letters + ": 09\u00e9\U0001f642")
        keys = rng.sample(range(1000), count)
        fields = {f"Field {key}": payload if pos == 0 else
                  random_text(rng, rng.randrange(24), "ae: 09").strip()
                  for pos, key in enumerate(keys)}
        if fields and index % 2:
            fields = {"Worksharing": "Enabled", **fields}
        expected = [(key, value.strip()) for key, value in fields.items()]
        parsed = read_basic(basic_stream(fields, rng.choice(["\r", "\n", "\r\n"]),
                                         rng.choice(["", " ", "\t"])))
        assert list(parsed.items()) == expected, index
        assert list(read_basic(basic_stream(parsed)).items()) == expected, index


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="A value containing Worksharing is mistaken for a header marker")
def test_basic_info_worksharing_inside_a_value():
    rng = random.Random(218199)
    fields = {"Description": random_text(rng, 12, string.ascii_letters) + " Worksharing"}
    assert read_basic(basic_stream(fields)) == fields


def test_project_information_zip_xml_round_trip():
    for index, rng in cases(218200):
        count = index if index <= len(PROJECT_TAGS) else rng.randrange(len(PROJECT_TAGS) + 1)
        fields = {}
        for pos, key in enumerate(rng.sample(PROJECT_TAGS, count)):
            size = size_at(max(0, index - 1), rng, TEXT_SIZES) if pos == 0 else rng.randrange(24)
            fields[key] = random_text(rng, size, "ab <> &\u00e9\U0001f642")
        # NOTE: the reader extracts lexical XML text, including entity spellings.
        encoded = {key: escape(value.strip()) for key, value in fields.items()}
        expected = {key: value for key, value in encoded.items() if value}
        parsed = read_project(project_stream(encoded, swap_case=bool(index % 2)))
        assert parsed == expected, index
        assert read_project(project_stream(parsed)) == parsed, index


def test_signed_id_byte_round_trip_and_plausibility():
    for index, rng in cases(218300):
        for width in (1, 2, 4, 8):
            sign = 1 << (8 * width - 1)
            boundaries = [-sign, -sign + 1, -1, 0, 1, sign - 2, sign - 1]
            if width == 8:
                boundaries += [-(2**31) - 1, -(2**31), 2**31 - 1, 2**31]
            value = boundaries[index] if index < len(boundaries) else rng.randrange(-sign, sign)
            encoded = value.to_bytes(width, "little", signed=True)
            unsigned = int.from_bytes(encoded, "little")
            decoded = rv._sc(unsigned, width)
            assert decoded == value, (index, width)
            assert decoded.to_bytes(width, "little", signed=True) == encoded
            assert rv._sc(decoded, width) == decoded
            in_window = -(2**31) <= value < 2**31
            assert rv._plausible(unsigned, width) is in_window
            assert rv._plausible(decoded, width) is in_window


@pytest.mark.parametrize(("cls", "retained"), [
    ("ProjectRevision", "m_sequenceNumber"), ("Level", "m_text"),
    ("Grid", "m_text"), ("ProjectPhase", "m_name"), ("ProjectInfo", "m_text"),
    ("Viewport", "m_dbViewId"), ("FamilySurrogate", "m_elemId"),
    ("FamSymSurrogate", "m_elemId"), ("GStyleElem", "m_categoryId"),
    ("CategoryElem", "m_ownerId"), ("ViewSheetSet", "m_orderedViewSheetList"),
    ("DBViewSchedule", "m_viewName"), ("Unknown", None),
])
def test_reduce_projection_fixed_point(cls, retained):
    for index, rng in cases(218400):
        size = size_at(index, rng, SIZES)
        fields = {f"discard_{n}": rng.getrandbits(64) for n in range(size)}
        expected = {}
        if retained and index % 3:
            expected[retained] = fields[retained] = rng.getrandbits(64)
        if cls == "Level" and index % 2:
            origin = tuple(rng.uniform(-1024, 1024) for _ in range(3))
            surface = {"m_origin": origin, "other": size}
            fields["m_pSurface"] = {"obj": surface} if index % 3 else surface
            expected["m_pSurface"] = {"m_origin": list(origin)}
        record = {"id": rng.getrandbits(32), "fields": fields}
        snapshot = deepcopy(record)
        reduced = rv._reduce(cls, record)
        assert reduced == {"id": record["id"], "fields": expected}, index
        assert rv._reduce(cls, reduced) == reduced, index
        assert record == snapshot, index


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="CategoryElem reduction drops its own flattened category fields")
def test_category_reduction_fixed_point():
    rng = random.Random(218499)
    name = random_text(rng, 12, string.ascii_letters)
    parent = -rng.randrange(1, 256)
    category = {"m_name": name, "m_parentCategoryId": parent}
    record = {"id": rng.getrandbits(32), "fields": {"m_pCategory": {"obj": category}}}
    reduced = rv._reduce("CategoryElem", record)
    assert reduced == {"id": record["id"], "fields": category}
    assert rv._reduce("CategoryElem", reduced) == reduced


@pytest.fixture
def history_codec(monkeypatch):
    # Supply the decoder boundary with a synthetic codec for in-memory records.
    monkeypatch.setitem(sys.modules, "rvtfmt", SimpleNamespace(
        inflate_stream=lambda data: (b"", zlib.decompress(data), b"")
    ))

    def format_history(records, rng):
        payload = bytearray()
        for user, timestamp in records:
            payload.extend(user.encode("utf-16le"))
            # High bits keep these IDs outside the printable UTF-16 name scan.
            ids = [rng.getrandbits(31) | 0x80008000 for _ in range(2)]
            payload.extend(struct.pack("<IIIII", 0, *ids, 0, timestamp))
        return MemoryContainer({HISTORY: zlib.compress(payload)})

    return format_history


def test_save_history_round_trip_and_file_info_summary(history_codec, monkeypatch):
    current = MemoryContainer({})
    monkeypatch.setattr(rv, "_paths", lambda: None)
    monkeypatch.setitem(sys.modules, "olefile", SimpleNamespace(
        OleFileIO=lambda path: current
    ))
    monkeypatch.setattr(rv, "os", SimpleNamespace(path=SimpleNamespace(
        getsize=lambda path: len(current.streams[HISTORY]), getmtime=lambda path: 0
    )))
    for index, rng in cases(218500):
        count = size_at(index, rng, SIZES)
        # NOTE: the history readers scan printable ASCII encoded as UTF-16LE.
        names = [f"{random_text(rng, rng.randrange(3, 26), string.ascii_letters)}{n}"
                 for n in range(count)]
        start = rng.randrange(1000000001, 2200000000 - 2 * count)
        # Double selected users, so editor ranking uses both count and stream order.
        records = [(name, start + 2 * n + offset) for n, name in enumerate(names)
                   for offset in range(1 + (n % 2))]
        rng.shuffle(records)
        for ordered in (records, records[::-1]):
            current = history_codec(ordered, rng)
            current.streams["BasicFileInfo"] = basic_stream({"Version": str(index)})
            current.streams["ProjectInformation"] = project_stream({"Author": "Synthetic"})
            current.streams["Partitions/0"] = None  # Listed but unreadable.
            parsed = rv.saves(current)
            assert parsed == ordered, index
            assert rv.saves(history_codec(parsed, rng)) == parsed, index
            first_seen = list(dict.fromkeys(user for user, _ in ordered))
            doubled = set(names[1::2])
            ranked = sorted(first_seen, key=lambda user: user not in doubled)[:30]
            assert rv.editors(current) == ranked, index
            summary = rv.file_info("synthetic")
            assert summary["file_size"] == len(current.streams[HISTORY])
            assert summary["mtime"] == datetime.fromtimestamp(0).isoformat(sep=" ")
            assert summary["info"] == {"Version": str(index)}
            assert summary["project"] == {"Author": "Synthetic"}
            assert summary["editors"] == ranked and summary["partitions"] == 1
            if ordered:
                assert summary["save_records"] == len(records)
                assert summary["last_saved_by"] == names[-1]
                last = max(timestamp for _, timestamp in records)
                assert summary["last_saved"] == datetime.fromtimestamp(
                    last, timezone.utc
                ).strftime("%Y-%m-%d %H:%M:%S UTC")
                assert summary["first_saved"] == datetime.fromtimestamp(
                    start, timezone.utc
                ).date().isoformat()
            else:
                assert "save_records" not in summary and "last_saved_by" not in summary


@pytest.mark.parametrize("reader", [rv.saves, rv.editors], ids=["saves", "editors"])
@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="A valid UTF-16 name is truncated to its printable ASCII suffix")
def test_history_utf16_name_round_trip(history_codec, reader):
    rng = random.Random(218599)
    user = "\u00e9" + random_text(rng, 12, string.ascii_letters)
    records = [(user, 1700000000)]
    expected = records if reader is rv.saves else [user]
    assert reader(history_codec(records, rng)) == expected


def test_index_build_and_load_return_same_projection(monkeypatch):
    cache = {}
    index = {}

    def load(path):
        try:
            return cache[path]
        except KeyError:
            raise FileNotFoundError(path) from None

    def build(path):
        cache[path] = deepcopy(index)
        return cache[path]

    monkeypatch.setitem(sys.modules, "rvtballet.elemindex",
                        SimpleNamespace(load=load, build=build))
    columns = {"id": "id", "cat": "cat", "owner_view": "ownerview",
               "family": "family", "class_tag": "tag", "has_header": "has_header"}
    for case, rng in cases(218600):
        size = size_at(case, rng, SIZES)
        index = {stored: [rng.randint(-1000, 1000) for _ in range(size)]
                 for stored in columns.values()}
        index["id"] = rng.sample(range(1000), size)
        index["has_header"] = [bool(rng.getrandbits(1)) for _ in range(size)]
        if case % 2:
            index["cat_resolved"] = [rng.choice([-(2**62), -2000011]) for _ in range(size)]
        expected = {key: index[stored] for key, stored in columns.items()}
        expected["cat_resolved"] = index.get("cat_resolved")
        path = f"synthetic/{case}"
        assert rv.elements_from_index(path) is None
        assert rv.elements_from_index(path, build=True) == expected
        assert rv.elements_from_index(path) == expected
        assert rv.elements_from_index(path, build=True) == expected


def test_decoder_setup_is_idempotent(monkeypatch):
    env = {}
    path = []
    existing = set()
    calls = []
    libc = SimpleNamespace(mallopt=lambda option, value: calls.append((option, value)))
    monkeypatch.setitem(sys.modules, "ctypes", SimpleNamespace(CDLL=lambda name: libc))
    monkeypatch.setitem(sys.modules, "rvtballet.plat", SimpleNamespace())
    monkeypatch.setattr(rv, "sys", SimpleNamespace(path=path))
    monkeypatch.setattr(rv, "os", SimpleNamespace(environ=env, path=SimpleNamespace(
        expanduser=lambda name: name.replace("~", "/synthetic"),
        isdir=existing.__contains__,
    )))
    for index, rng in cases(218700):
        reader = f"/synthetic/reader-{rng.getrandbits(32):08x}"
        defaults = ["/synthetic/rvt-research", "/synthetic/src/rvt-core/python"]
        candidates = [reader, *defaults]
        existing.clear()
        existing.update(candidate for candidate in candidates if rng.getrandbits(1))
        path[:] = [candidate for candidate in candidates if rng.getrandbits(1)]
        expected_path = list(dict.fromkeys(
            path + [candidate for candidate in candidates if candidate in existing]
        ))
        env.clear()
        env["RVT_READER_DIR"] = reader
        if index % 2:
            env["RVT_THREADS"] = str(rng.randrange(2, 33))
        expected_threads = env.get("RVT_THREADS", "1")
        calls.clear()
        for _ in range(2):
            rv._paths()
            rv._tune()
            assert path == expected_path, index
            assert env["RVT_THREADS"] == expected_threads, index
        assert calls == [(-8, 1), (-8, 1)]
