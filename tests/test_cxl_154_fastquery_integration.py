"""Exercise the query CLI with in-memory-built CFB and synthetic records."""

import gzip
import json
import multiprocessing
import os
import random
import struct

import pytest

from rvtballet import fastquery, gzcheck, rvtfile, stable


CLASSES = {12: "CategoryElem", 13: "SWall", 14: "Floor"}
CATEGORY_NAMES = {-2000011: "Walls", -2000032: "Floors"}
PARTITION = "Partitions/0"
FREE, END, FAT = 0xFFFFFFFF, 0xFFFFFFFE, 0xFFFFFFFD


def compound_file(payload):
    """Build a version 3 CFB with one regular-sector stream and one FAT."""
    sector_size = 512
    stream = payload.ljust(max(4096, len(payload)), b"\0")
    count = (len(stream) + sector_size - 1) // sector_size
    assert count + 2 <= 128

    header = bytearray(sector_size)
    header[:8] = bytes.fromhex("D0CF11E0A1B11AE1")
    struct.pack_into("<5H", header, 24, 0x3E, 3, 0xFFFE, 9, 6)
    struct.pack_into("<9I", header, 40, 0, 1, 1, 0, 4096, END, 0, END, 0)
    struct.pack_into("<109I", header, 76, 0, *([FREE] * 108))

    allocation = [FAT, END, *range(3, count + 2), END]
    fat = struct.pack("<128I", *allocation, *([FREE] * (128 - len(allocation))))
    directory = bytearray(sector_size)
    for index, (name, kind, child, first, size) in enumerate([
        ("Root Entry", 5, 1, END, 0),
        ("Partitions", 1, 2, 0, 0),
        ("0", 2, FREE, 2, len(stream)),
    ]):
        offset = index * 128
        encoded = (name + "\0").encode("utf-16le")
        directory[offset:offset + len(encoded)] = encoded
        struct.pack_into("<HBBIII", directory, offset + 64,
                         len(encoded), kind, 1, FREE, FREE, child)
        struct.pack_into("<IQ", directory, offset + 116, first, size)
    return bytes(header) + fat + bytes(directory) + stream.ljust(count * sector_size, b"\0")


def build_model(seed, damaged_field=None):
    """Generate source records and encode them into independently framed members."""
    rng = random.Random(seed)
    count = rng.randint(7, 20)
    ids = rng.sample(range(100, 10000), count + 2)
    parents = dict(zip(ids[:2], CATEGORY_NAMES))
    records = [(eid, 12, {"m_pCategory": {"obj": {
        "m_name": "Synthetic-%x" % rng.getrandbits(32),
        "m_parentCategoryId": parent % 2**64,
    }}}, None) for eid, parent in parents.items()]
    source = []
    for index, eid in enumerate(ids[2:]):
        tag = rng.choice((13, 14))
        category = rng.choice(tuple(parents) if index == 0 else (*parents, *CATEGORY_NAMES, -1))
        owner = rng.choice((-1, rng.randint(1, 99)))
        family = rng.choice((-1, rng.randint(1, 99)))
        low = [rng.randint(-200, 200) / 4 for _ in range(3)]
        high = [value + rng.randint(0, 80) / 4 for value in low]
        bbox = [low, high] if rng.randrange(2) else None
        source.append((eid, tag, category, owner, family, bbox))
        records.append((eid, tag, {}, {
            "m_categroryId": category % 2**64,
            "m_ownerViewId": owner % 2**64,
            "m_familyId": family % 2**64,
            "m_classDef": {"m_ref": tag},
            "m_pBBox": {"obj": {"m_minmax": bbox}},
        }))

    rng.shuffle(records)
    batches = (records[:2], records[2:5], records[5:])
    frames = []
    for index, batch in enumerate(batches):
        raw = b"".join(json.dumps(record).encode("ascii") + b"\n" for record in batch)
        member = bytearray(gzip.compress(raw, mtime=0))
        if index == 1 and damaged_field is not None:
            member[{"crc": -8, "isize": -4}[damaged_field]] ^= 1
        footer = rng.getrandbits(64).to_bytes(8, "little")
        frames.append(struct.pack("<6I", 1, 0, len(member) + len(footer), len(raw), 0, 0)
                      + member + footer)
    return b"".join(frames), ids, parents, source


class SyntheticDecoder:
    """Translate the fixture's JSON lines into the native decoder's result shape."""

    def extract_chunk(self, chunk, tags, header_tag, only_ids, _):
        records, headers = {}, {}
        for line in chunk.splitlines():
            eid, tag, fields, header = json.loads(line)
            if only_ids is not None and eid not in only_ids:
                continue
            if tag in tags:
                records.setdefault((eid, CLASSES[tag]), {"id": eid, "fields": fields})
            if header_tag == 15 and header is not None:
                headers.setdefault(eid, header)
        return list(records.items()), list(headers.items())


def expected_rows(source, parents):
    """Compute complete output from the generated model's signed source values."""
    rows = []
    for eid, tag, category, owner, family, bbox in sorted(source):
        builtin = parents.get(category, category)
        rows.append({
            "id": eid,
            "class": CLASSES[tag],
            "category_id": builtin,
            "category": CATEGORY_NAMES.get(builtin, "(no category: other)"),
            "owner_view": owner,
            "family": family,
            "bbox_ft": bbox[0] + bbox[1] if bbox is not None else None,
        })
    return rows


@pytest.fixture
def query(tmp_path, monkeypatch):
    olefile = pytest.importorskip("olefile")
    np = pytest.importorskip("numpy")
    monkeypatch.setenv("RVTBALLET_NO_STABLE", "0")
    monkeypatch.setenv("RVT_Q_RETRIES", "0")
    monkeypatch.setenv("RVT_Q_ZLIB", "1")
    monkeypatch.setenv("RVT_Q_HDR_TASK_MB", "0.000001")
    monkeypatch.setenv("RVT_Q_HDR_OVERLAP_KB", "1")
    monkeypatch.delenv("RVT_Q_TRACE", raising=False)
    monkeypatch.setattr(fastquery, "_LD", [])
    monkeypatch.setattr(stable, "_ACTIVE", [])
    path = tmp_path / "synthetic.rvt"

    def run(payload, ids, workers=1):
        image = compound_file(payload)
        path.write_bytes(image)
        os.utime(path, (1, 1))
        before = path.read_bytes()
        output = []
        decoder = SyntheticDecoder()
        fd = os.open(path, os.O_RDONLY)

        def setup(filename, _log):
            assert filename == str(path)
            with olefile.OleFileIO(filename) as ole:
                stream = fastquery.Stream(ole, PARTITION)
            st = os.fstat(fd)
            state = fastquery._G
            state.update(
                path=filename, fd=fd,
                st0=(st.st_size, st.st_mtime_ns, st.st_ino, st.st_dev),
                damaged=0, pns=[PARTITION], streams={PARTITION: stream},
                cls=[{"name": name} for name in CLASSES.values()],
                cnames=CLASSES.copy(), W=8, EH=15, rd=decoder, rd_full=decoder,
                ids=np.array(sorted(ids), dtype=np.uint64),
                owned=np.array([], dtype=np.uint64),
            )
            return state

        try:
            with monkeypatch.context() as patch:
                patch.setattr(fastquery, "_G", {"catnames": CATEGORY_NAMES.copy()})
                patch.setattr(fastquery, "_setup", setup)
                status = fastquery.main(
                    ["elements", str(path), "--json", "--workers", str(workers),
                     "--quiet-secs", "1"],
                    say=output.append,
                )
        finally:
            os.close(fd)
            assert path.read_bytes() == before == image
            assert list(tmp_path.iterdir()) == [path]
        return status, output

    return run


@pytest.mark.parametrize("seed", range(0xC154, 0xC154 + 100))
def test_elements_from_seeded_partition(query, seed, capsys):
    payload, ids, parents, source = build_model(seed)
    assert gzcheck.member_report(payload) == (3, [], None)
    status, output = query(payload, ids)
    assert status == 0
    assert json.loads("\n".join(output)) == expected_rows(source, parents)
    assert capsys.readouterr() == ("", "")


@pytest.mark.skipif("fork" not in multiprocessing.get_all_start_methods(),
                    reason="fastquery's worker pool requires fork")
def test_elements_with_fork_workers(query):
    payload, ids, parents, source = build_model(0xC154)
    status, output = query(payload, ids, workers=2)
    assert status == 0
    assert json.loads("\n".join(output)) == expected_rows(source, parents)


def test_reducer_failure_after_first_record(query, monkeypatch, capsys):
    payload, ids, _, _ = build_model(0xC154)
    reduce_record = rvtfile._reduce
    reduced = []

    def fail_on_second(class_name, record):
        if reduced:
            raise RuntimeError("injected sibling reducer failure")
        result = reduce_record(class_name, record)
        reduced.append(result)
        return result

    monkeypatch.setattr(rvtfile, "_reduce", fail_on_second)
    assert query(payload, ids) == (1, [])
    assert len(reduced) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "injected sibling reducer failure" in captured.err


def test_crc_damage_is_reported(query, capsys):
    payload, ids, parents, source = build_model(0xC154, "crc")
    assert gzcheck.member_report(payload) == (3, [1], None)
    status, output = query(payload, ids)
    assert status == 3
    assert json.loads("\n".join(output)) == expected_rows(source, parents)
    assert "1 compressed blocks" in capsys.readouterr().err


@pytest.mark.xfail(strict=True, reason="inflate_run accepts an incorrect gzip ISIZE")
def test_isize_damage_is_reported(query, capsys):
    payload, ids, _, _ = build_model(0xC154, "isize")
    assert gzcheck.member_report(payload) == (3, [1], None)
    status, _ = query(payload, ids)
    assert (status, "1 compressed blocks" in capsys.readouterr().err) == (3, True)


@pytest.mark.xfail(strict=True, reason="main publishes rows before the closing guard verifies")
def test_closing_guard_failure_withholds_answer(query, monkeypatch, capsys):
    payload, ids, _, _ = build_model(0xC154)
    fingerprint = stable.fingerprint
    samples = []

    def change_at_close(path):
        sample = fingerprint(path)
        samples.append(sample)
        if len(samples) == 2:
            return stable.Fingerprint((*sample[:-1], "injected different hash"))
        return sample

    monkeypatch.setattr(stable, "fingerprint", change_at_close)
    status, output = query(payload, ids)
    assert status == 75
    assert len(samples) == 2 and samples[0] == samples[1]
    captured = capsys.readouterr()
    assert "sampled content changed" in captured.err
    assert captured.out == ""
    assert output == []
