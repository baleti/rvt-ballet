"""Exercise segedit against seeded byte buffers and explicit dependency doubles."""
import hashlib
import io
import json
import os
import random
import struct
import sys
from types import SimpleNamespace as NS
import zlib

import pytest

from rvtballet import segedit as se


def data(n, seed=32):
    return random.Random(seed).randbytes(n)


def put(buf, offset, fmt, *values):
    struct.pack_into('<' + fmt, buf, offset, *values)


def gzip_member(raw, level=9):
    compressor = zlib.compressobj(level, zlib.DEFLATED, -15)
    return (bytes.fromhex('1f8b080000000000000b')
            + compressor.compress(raw) + compressor.flush()
            + struct.pack('<II', zlib.crc32(raw), len(raw)))


def run(raws):
    payload = bytearray(data(44))
    positions = []
    for k, raw in enumerate(raws):
        pos = len(payload)
        member = gzip_member(raw)
        stored = len(member) + 8
        put(payload, pos - 20, 'III', 0, stored, len(raw))
        footer = bytearray(data(32, k))
        put(footer, 2, 'I', stored)
        payload.extend(member + footer)
        positions.append((pos, pos + len(member), len(raw), stored))
    return payload, positions


def memory_part(raws):
    payload, positions = run(raws)
    sp = se.SegPart.__new__(se.SegPart)
    sp.name = 'Partitions/1'
    sp.payload = lambda a, n: bytes(payload[a:a + n])
    sp.plen = len(payload)
    sp._walk()
    assert sp.mem == positions
    return sp, payload


@pytest.fixture(autouse=True)
def isolate_environment(monkeypatch):
    monkeypatch.setattr(sys, 'path', list(sys.path))
    monkeypatch.setattr(se, '_SCAN', {})
    monkeypatch.setenv('RVT_GEOM', '1')
    monkeypatch.setenv('RVTBALLET_EDIT_BACKEND', 'rvtedit')


def dependency(monkeypatch, name, **attributes):
    module = NS(**attributes)
    monkeypatch.setitem(sys.modules, name, module)
    parent, _, child = name.rpartition('.')
    if parent in sys.modules:
        monkeypatch.setattr(sys.modules[parent], child, module, raising=False)
    return module


def test_paths_expands_and_prepends_once(monkeypatch, tmp_path):
    monkeypatch.setenv('RVTBALLET_EDITLAB', str(tmp_path))
    monkeypatch.setenv('RVTBALLET_WRITELAB', str(tmp_path))
    monkeypatch.delenv('RVT_GEOM')
    se._paths()
    se._paths()
    assert sys.path.count(str(tmp_path)) == 1
    assert os.environ['RVT_GEOM'] == '1'


def test_sector_chain_pages_and_light_reader(monkeypatch):
    raw = data(65000)
    payload, positions = run([raw, data(73, 7)])
    payload.extend(data(17))
    page = 64896
    parity = data(353, 3)
    stored = payload[:page] + parity + payload[page:] + parity
    ss = 512
    count = (len(stored) + ss - 1) // ss
    chain = list(reversed(range(count)))
    fat = [0xffffffff] * count
    for current, following in zip(chain, chain[1:]):
        fat[current] = following
    blocks = [stored[i:i + ss].ljust(ss, b'\0')
              for i in range(0, len(stored), ss)]
    container = data(ss) + b''.join(reversed(blocks))
    ole = NS(direntries=[NS(size=len(stored), isectStart=chain[0])],
             _find=lambda name: 0, sectorsize=ss, minisectorcutoff=4096,
             fat=fat)
    dependency(monkeypatch, 'olefile', OleFileIO=lambda path: ole)
    dependency(monkeypatch, 'ecc', data_capacity=lambda size: size - 353)
    reads = []
    monkeypatch.setattr(se, 'open', lambda *args: NS(fileno=lambda: 17), raising=False)

    def pread(fd, n, offset):
        assert fd == 17
        reads.append((offset, n))
        return container[offset:offset + n]

    monkeypatch.setattr(os, 'pread', pread)
    with monkeypatch.context() as m:
        m.setattr(zlib, 'decompressobj', lambda *args: pytest.fail('walk inflated'))
        sp = se.SegPart('memory', 'Partitions/1')
    assert sum(n for _, n in reads) < 4300
    assert sp.chain == chain
    assert sp.mem == positions
    assert sp.offs == [0, 65000, 65073]
    assert sp.jlen == 65073
    assert sp.npages() == 2
    assert [sp.page_len(i) for i in range(2)] == [65249, len(stored) - 65249]
    assert [sp.page_cap(i) for i in range(2)] == [64896, len(payload) - 64896]
    assert sp.stored(64890, 370) == stored[64890:65260]
    assert sp.payload(64890, 370) == payload[64890:65260]
    assert sp.payload(len(payload) - 3, 100) == payload[-3:]
    assert sp.stored(len(stored) - 3, 100) == stored[-3:]
    assert sp.member_raw(0) == raw
    assert sp.frame_before(0) == (0, payload[:44])
    start = positions[1][0] - 32
    assert sp.frame_before(1) == (start, payload[start:start + 32])
    end = positions[0][1]
    assert sp.frame_after(0) == (end, payload[end:end + 8])
    reads.clear()
    light = se.SegPart.light('memory', sp.meta())
    assert reads == []
    assert light.meta() == sp.meta()
    assert light.member_raw(1) == data(73, 7)

    ole.direntries[0].size = 4095
    with pytest.raises(se.Refused, match='mini stream'):
        se.SegPart('memory', sp.name)
    ole.direntries[0].size = len(stored)
    ole.fat[chain[0]] = 0xffffffff
    with pytest.raises(se.Refused, match='shorter'):
        se.SegPart('memory', sp.name)


def test_walk_stops_at_interlude_and_checks_footer():
    sp, buf = memory_part([data(80)])
    end = sp.mem[0][1]
    more, _ = run([data(20)])
    buf.extend(data(9) + more)
    sp.plen = len(buf)
    sp._walk()
    assert len(sp.mem) == 1
    buf[end + 2] ^= 1
    with pytest.raises(se.Refused, match='footer'):
        sp._walk()
    buf[sp.st0] ^= 1
    # The first magic may now be in the second run, but past the 4096-byte probe.
    buf[100:100] = data(4096, 7)
    sp.plen = len(buf)
    with pytest.raises(se.Refused, match='no gzip'):
        sp._walk()


@pytest.mark.parametrize('field', ['header', 'crc', 'isize'])
def test_member_integrity_check_is_optional(field):
    raw = data(40)
    sp, buf = memory_part([raw])
    pos, end, _, _ = sp.mem[0]
    buf[{'header': pos + 4, 'crc': end - 8, 'isize': end - 4}[field]] ^= 1
    with pytest.raises(se.Refused, match='unexpected gzip header|CRC/ISIZE'):
        sp.member_raw(0)
    assert sp.member_raw(0, check=False) == raw


def test_scan_worker_keeps_sixteen_byte_edges_and_joined_offsets():
    sp, _ = memory_part([data(30), data(60, 21)])
    raw = sp.member_raw(1)
    se._SCAN['sp'] = sp
    hits, tails = se._scan_worker(([1], [raw[5:9]]))
    assert hits == {raw[5:9]: [35]}
    assert tails == {1: (raw[:16], raw[-16:])}


def session(raws, width=4):
    sp, payload = memory_part(raws)
    s = se.Session.__new__(se.Session)
    s.ctx = NS(W=width, hs=12 + width, IDF='<I' if width == 4 else '<Q')
    s.sp, s.pn, s.J = sp, sp.name, se.Joined(sp)
    s.edits, s.expect, s.touched, s.occ, s.workers = [], [], set(), {}, 1
    s.firstrec = 0
    return s, payload


def test_ctx_reads_schema_only_and_sorts_partitions(monkeypatch):
    fmt = data(40)
    parsed = data(30)
    opened = []

    def openstream(name):
        opened.append(name)
        assert name == 'Formats/Latest'
        return io.BytesIO(fmt)

    ole = NS(openstream=openstream, listdir=lambda streams: [
        ['Partitions', '2'], ['Other'], ['Partitions', '1']])
    dependency(monkeypatch, 'olefile', OleFileIO=lambda path: ole)
    dependency(monkeypatch, 'rvtfmt', inflate_stream=lambda raw: (None, parsed)
               if raw == fmt else pytest.fail('wrong stream'))
    dependency(monkeypatch, 'fmt_parser', parse=lambda raw: ([raw], None))
    dependency(monkeypatch, 'rvt_scan', id_size=lambda cls: 8)
    dependency(monkeypatch, 'rvt_decode', Schema=lambda cls: NS(by={'ElementHeader': 3}),
               Dec=lambda schema, idsize: NS(schema=schema, idsize=idsize))
    dependency(monkeypatch, 'rvt_inventory', element_tags=lambda cls: {13})
    monkeypatch.setitem(sys.modules, 'rvt_es', None)
    ctx = se.Ctx('memory')
    assert ctx.cls == [parsed]
    assert ctx.parts == ['Partitions/1', 'Partitions/2']
    assert (ctx.W, ctx.hs, ctx.IDF, ctx.EHT) == (8, 20, '<Q', struct.pack('<H', 15))
    assert ctx.dec.es_schemas == {}
    assert ctx.etags == {13}
    assert opened == ['Formats/Latest']


def test_session_selects_partition_and_legacy_region(monkeypatch):
    s, buf = session([data(40), data(39), data(47)])
    for k, (x1, x2) in enumerate(((3, 4), (2, 7), (2, 15))):
        put(buf, s.sp.mem[k][0] - 20, 'I', x1)
        put(buf, s.sp.mem[k][0] - 12, 'I', x2)
    s.ctx.parts, s.ctx.o = ['Partitions/1', 'Partitions/2'], object()
    monkeypatch.setattr(se, 'Ctx', lambda path: s.ctx)
    monkeypatch.setattr(se, 'SegPart', lambda path, name, o: s.sp)
    with pytest.raises(se.Refused, match='single-partition'):
        se.Session('memory')
    selected = se.Session('memory', part='Partitions/2', workers=3)
    assert selected.pn == 'Partitions/2'
    assert selected.workers == 3
    assert selected.mhs == [12, 16, 16]
    assert selected.firstrec == 1
    assert [selected.member_hs(k) for k in range(3)] == [12, 16, 16]
    for k in (1, 2):
        put(buf, s.sp.mem[k][0] - 12, 'I', 9)
    with pytest.raises(se.Refused, match='legacy'):
        selected._legacy_check()
    put(buf, s.sp.mem[0][0] - 20, 'I', 0)
    # NOTE: zero X1 is treated as the expected header size without measurement.
    selected._legacy_check()
    assert selected.firstrec == 0


@pytest.mark.parametrize('year,allowed', [('2020', False), ('2024', True),
                                         ('2025', True), ('2026', True),
                                         ('invalid', False)])
def test_year_gate_is_cached(monkeypatch, year, allowed):
    calls = []
    monkeypatch.setattr(se, 'file_version', lambda path: calls.append(path) or year)
    s = se.Session.__new__(se.Session)
    s.ctx = NS(path='memory')
    assert s.fit_allowed() is allowed
    assert s.year() == (int(year) if year.isdigit() else None)
    assert calls == ['memory']


def test_known_ids_and_occurrence_cache(monkeypatch):
    s, _ = session([data(40)], width=8)
    s.ctx.o = object()
    calls = []
    dependency(monkeypatch, 'rvtballet.elemindex',
               _ids=lambda ole, width: calls.append((ole, width)) or ['7', 9, 9])
    assert s.known_ids() == s.known_ids() == {7, 9}
    assert calls == [(s.ctx.o, 8)]

    def scan(sp, patterns, workers):
        calls.append(patterns)
        return {p: [1, 3] for p in patterns}

    monkeypatch.setattr(se, 'occurrences', scan)
    assert s.ids_occ([7, 9]) == {7: [1, 3], 9: [1, 3]}
    assert s.ids_occ([9]) == {9: [1, 3]}
    assert calls[1:] == [[struct.pack('<Q', 7), struct.pack('<Q', 9)]]


def test_decode_rebases_log_and_retries_window(monkeypatch):
    s, _ = session([data(2000)])
    monkeypatch.setattr(se, 'WIN', 128)
    windows = []

    def record(buf, off, short):
        windows.append((len(buf), off, short, s.ctx.dec.trace))
        s.ctx.dec.log.append((0, 'value', off + 2, off + 4, 17, 'extra'))
        return {'fields': {}}, len(buf) if len(windows) == 1 else off + 9

    s.ctx.dec = NS(record=record)
    r, q, log = s._decode(170, True, trace=False)
    assert r == {'fields': {}}
    assert windows == [(128, 64, True, False), (1894, 64, True, False)]
    assert q == 179
    assert log == [(0, 'value', 172, 174, 17, 'extra')]


def test_trace_and_template_select_ordered_records():
    eid = 700
    buf = bytearray(data(400))
    for k, tag in [(8, 13), (40, 13), (80, 13), (120, 14),
                   (160, 14), (200, 13), (250, 13), (300, 13)]:
        put(buf, k, 'IIH', eid, 10, tag)
        if tag == 13:
            put(buf, k + 8, 'IH', 8, tag)
            put(buf, k + 20, 'I', 8 if k != 200 else 9)
    s, _ = session([buf])
    s.ctx.etags = {13}
    s.ctx.cls = [None] * 4
    s.ctx.EHT = struct.pack('<H', 14)
    s.occ[eid] = [1, 8, 40, 80, 120, 160, 200, 250, 300, 399]

    def decode(i, short):
        if i == 4:
            raise ValueError('bad record')
        return ({'fields': {'m_id': 0 if i == 36 else eid}, 'class': 'FamilyInstance'},
                i + 25, [(0, 'field', i + 5, i + 7, 8)])

    s._decode = decode
    assert s.trace(eid)[0] == 76
    template = s.template(eid)
    assert template['rec'] == buf[76:101]
    assert template['_hk'] == 120
    assert template['hdr'] == buf[120:138]
    assert template['_zk'] == 250
    assert template['item'] == buf[250:270]
    assert template['_zone'] == [(246, 24), (296, 24)]
    assert template['log'] == [('field', 5, 7, 8)]
    assert template['hlog'] == [('field', 1, 3, 8)]
    s.occ[eid] = [1, 399]
    with pytest.raises(se.Refused, match='no decodable'):
        s.trace(eid)


@pytest.mark.parametrize('short', [False, True])
def test_modify_lengths_adler_next_link_and_dirty_copies(short):
    original = data(64)
    s, _ = session([original[:32], original[32:]])
    replacement = data(3, 75)
    result = s._modify(0, 32, {'short': short}, [(24, 2, replacement)])
    want = bytearray(original[:24] + replacement + original[26:32])
    if not short:
        put(want, 12, 'I', 17)
    put(want, 8, 'I', zlib.adler32(want[12 if short else 16:]))
    assert result == want
    assert s.touched == {0, 1}
    assert s.dirty_raws() == {0: bytes(want), 1: struct.pack('<I', 17) + original[36:]}
    assert s.J.get(0, 64) == original


def test_spans_touch_and_reverse_order():
    original = data(32)
    s, _ = session([original[:16], original[16:]])
    new = bytes(b ^ 255 if i in (1, 2, 4) else b for i, b in enumerate(original[:8]))
    s._spans(0, original[:8], new, 'runs')
    assert s.edits == [(1, 2, new[1:3], 'runs'), (4, 1, new[4:5], 'runs')]
    s._replace(0, 0, data(2))
    s.touch(15, 2)
    assert s.dirty_raws() == {0: data(2) + new + original[8:16], 1: original[16:]}
    s._replace(15, 2, data(2))
    with pytest.raises(se.Refused, match='crosses'):
        s.dirty_raws()
    s._replace(15, 1, data(1))
    with pytest.raises(se.Refused, match='overlapping'):
        s.dirty_raws()
    with pytest.raises(AssertionError):
        s._spans(0, data(3), data(4))


def test_modify_spanning_record_requires_constant_length():
    raw = data(60)
    s, _ = session([raw[:20], raw[20:]])
    result = s._modify(0, 40, {'short': False}, [(32, 1, data(1, 8))])
    assert b''.join(s.dirty_raws().values()) != raw
    assert b''.join(s.dirty_raws()[k] for k in (0, 1))[:40] == result
    with pytest.raises(se.Refused, match='size-changing'):
        s._modify(0, 40, {'short': False}, [(32, 1, data(2, 8))])


def edit_dependency(monkeypatch, **attrs):
    def value_entry(log, kind, entry):
        candidate = log[log.index(entry) + 1]
        if candidate[1] == 'ParamValue%s.m_value' % kind and candidate[2] == entry[3]:
            return candidate

    return dependency(monkeypatch, 'rvtballet.edit', _value_entry=value_entry,
                      _eid_val=int, EditError=ValueError, _check_text=lambda v: None, **attrs)


@pytest.mark.parametrize('kind,old,new,fmt', [
    ('AString', 'old', 'new\U0001f600', None),
    ('Double', 1.5, 2.25, '<d'), ('Int', -7, 123, '<i')])
def test_parameter_write_uses_contiguous_typed_span(monkeypatch, kind, old, new, fmt):
    edit_dependency(monkeypatch, _pid_for=lambda name: [-2, -3],
                    _check_wall_height_pid=lambda *args: None)
    encode = (lambda v: struct.pack(fmt, v)) if fmt else (
        lambda v: struct.pack('<I', len(v.encode('utf-16le')) // 2) + v.encode('utf-16le'))
    buf = bytearray(data(70))
    before, after = encode(old), encode(new)
    buf[40:40 + len(before)] = before
    s, _ = session([buf])
    log = [(0, 'ParamValue%s.m_paramId' % kind, 36, 40, '-3'),
           (0, 'ParamValue%s.m_value' % kind, 40, 40 + len(before), old)]
    s.trace = lambda eid: (0, {'short': False}, log, 60)
    assert s.resolve_pid(7, 'name', kind) == -3
    if kind == 'AString':
        with pytest.raises(se.Refused, match='expected'):
            s.set_string_pid(7, -3, new, expect='wrong')
        assert s.edits == []
        s.set_string_pid(7, -3, new, expect=old)
        assert s.expect == [(7, 'astr', -3, new)]
    else:
        s.set_num(dict(eid=7, param='name', pids=[-2, -3], kind=kind, value=new))
        assert s.expect == [(7, 'num', (kind, -3), new)]
    assert s.dirty_raws()[0][40:40 + len(after)] == after


@pytest.mark.parametrize('name,cls,op,message', [
    ('Element.m_locked', 'FamilyInstance', 'rotate', 'pinned'),
    ('FamInstCurveDriver.x', 'FamilyInstance', 'rotate', 'curve-located'),
    ('Trf.m_or', 'FamilyInstance', 'move', '0,0,0'),
    ('LinearDimString.x', 'FamilyInstance', 'move', 'dimension'),
    ('other', 'Wall', 'move', 'not VM-verified'),
    ('other', 'Wall', 'rotate', 'FamilyInstance'),
])
def test_geometry_guards(monkeypatch, name, cls, op, message):
    edit_dependency(monkeypatch, MOVE_VM_VERIFIED={'FamilyInstance'})
    raw = struct.pack('<3d', 0, 0, 0) if name == 'Trf.m_or' else data(24)
    s, _ = session([raw])
    log = [(0, name, 0, 24 if name == 'Trf.m_or' else 1, None)]
    with pytest.raises(se.Refused, match=message):
        s._guards_geom(7, dict(_rlog=log, cls=cls), op)


@pytest.mark.parametrize('op,args', [('move', (1., 2., -3.)), ('rotate', (45.,))])
def test_geometry_delegate_and_duplicate_zone_selection(monkeypatch, op, args):
    raw = bytearray(data(160))
    raw[120:132] = raw[100:112]
    s, _ = session([raw])
    r = {'short': False}
    template = dict(rec=bytes(raw[:32]), hdr=bytes(raw[60:80]),
                    item=bytes(raw[100:112]), _i=0, _q=32, _hk=60,
                    _zone=[(116, 12)], _r=r, _rlog=[], cls='FamilyInstance')
    s.template = lambda eid: template
    s.occ[7] = [100, 120]
    edit_dependency(monkeypatch, MOVE_VM_VERIFIED={'FamilyInstance'})

    def transform(fake, T, *values):
        assert fake.g.W == 4
        assert T is template
        assert values == args
        return (T['hdr'][:-1] + data(1, 71), T['rec'][:-1] + data(1, 72),
                T['item'][:-1] + data(1, 73)) + ((3,) if op == 'move' else ())

    dependency(monkeypatch, 'rvtedit', Edit=NS(_shifted=transform, _rotated=transform))
    getattr(s, op)(7, *args)
    edited = s.dirty_raws()[0]
    assert edited[31:32] == data(1, 72)
    assert edited[64:68] == edited[80:84] == struct.pack('<I', 12)
    assert edited[79:80] == data(1, 71)
    assert edited[100:112] == raw[100:112]
    assert edited[131:132] == data(1, 73)
    assert s.expect == [(7, op, args if op == 'move' else args[0], template)]
    template['_zone'] = [(96, 12), (116, 12)]
    with pytest.raises(se.Refused, match='not unique'):
        getattr(s, op)(7, *args)
    with pytest.raises(se.Refused, match='size-changing geometry'):
        s._apply_geom(7, template, b'', template['rec'], template['item'])


def test_frame_fields_validate_arithmetic_chain_and_size_limit():
    raw = bytearray(data(24))
    put(raw, 8, 'I', 8)
    s, buf = session([raw])
    put(buf, 24, 'I', 1)
    put(buf, 32, 'I', 8)
    assert s._frame_fields(0, raw) == (1, 8)
    longer = bytearray(raw + data(4))
    put(longer, 8, 'I', 12)
    assert s._frame_fields(0, longer) == (1, 12)
    put(longer, 8, 'I', 100)
    with pytest.raises(se.Refused, match='record count'):
        s._frame_fields(0, longer)
    put(buf, 32, 'I', 9)
    with pytest.raises(se.Refused, match='stored X2'):
        s._frame_fields(0, raw)

    s, _ = session([data(131088)])
    assert s._frame_fields(0, s.J.raw(0)) == (0, 131088)
    with pytest.raises(se.Refused, match='size limit'):
        s._frame_fields(0, s.J.raw(0) + data(1))


@pytest.mark.parametrize('mode', ['fit', 'shift', 'auto-fallback', 'auto-old-year'])
def test_build_frame_patches_and_layout_selection(monkeypatch, mode):
    raw = data(60)
    s, _ = session([raw, data(32)])
    s._year = 2020 if mode == 'auto-old-year' else 2024
    s._replace(0, 1, bytes([raw[0] ^ 255]))
    s.touch(60, 1)
    calls = []

    def encode(raw, header, budget):
        assert header[:4] == se.GZ
        calls.append(budget)
        if budget is not None and mode == 'auto-fallback':
            raise ValueError('budget')
        if budget is None:
            return gzip_member(raw + b'\0' * 8)
        return gzip_member(raw)

    dependency(monkeypatch, 'rvtw', gz_member=encode)
    patches, delta, info = s.build(mode.split('-')[0])
    assert info['dirty'] == [0, 1]
    assert patches == sorted(patches)
    if mode == 'fit':
        assert delta == 0
        assert len(patches) == len(calls) == 1
        assert calls[0] == s.sp.mem[0][1] - s.sp.mem[0][0] - 18
    else:
        assert delta > 0
        assert [offset for offset, old, _ in patches if old == 12] == [
            24, s.sp.mem[1][0] - 20]
        assert [offset for offset, old, _ in patches if old == 4] == [
            end + 2 for _, end, _, _ in s.sp.mem]
        assert info['mode'] == 'shift'
    if mode.startswith('auto'):
        assert info['fallback']
    if mode == 'auto-old-year':
        with pytest.raises(se.Refused, match='Revit 2020'):
            s.build('fit')


def page_view(buf):
    return NS(plen=len(buf), payload=lambda a, n: bytes(buf[a:a + n]),
              npages=lambda: (len(buf) + se.PAGE_PAYLOAD - 1) // se.PAGE_PAYLOAD,
              page_cap=lambda p: min(se.PAGE_PAYLOAD, len(buf) - p * se.PAGE_PAYLOAD),
              page_len=lambda p: min(se.PAGE_PAYLOAD, len(buf) - p * se.PAGE_PAYLOAD) + 4)


@pytest.mark.parametrize('growth', [-4, 0, 4])
def test_page_mapping_growth_shrink_and_ecc_delegate(monkeypatch, growth):
    buf = data(64896 * 3 - 10) + b'\0' * 8
    s = se.Session.__new__(se.Session)
    s.sp = page_view(buf)

    def parity(raw, size):
        assert size == len(raw) + 4
        return raw + struct.pack('<I', zlib.crc32(raw))

    dependency(monkeypatch, 'ecc', parity=parity)
    off = 64896 + 5
    new = data(8 + growth, 9)
    pages = list(s.new_stream_pages([(off, 8, new)], growth))
    want = (buf[:off] + new + buf[off + 8:] + b'\0' * 4)[:len(buf)]
    assert [p for p, _ in pages] == ([1, 2] if growth else [1])
    for p, page in pages:
        payload = want[p * 64896:(p + 1) * 64896]
        assert page == parity(payload, len(payload) + 4)
    s.sp = page_view(data(100))
    with pytest.raises(se.Refused, match='no zero pad'):
        list(s.new_stream_pages([(0, 1, data(5))], 4))


@pytest.mark.xfail(strict=True, raises=IndexError, reason='Empty patch list indexes patches[0]')
def test_no_change_yields_no_pages(monkeypatch):
    dependency(monkeypatch, 'ecc')
    s = se.Session.__new__(se.Session)
    s.sp = page_view(data(100))
    assert list(s.new_stream_pages([], 0)) == []


def test_page_byte_verifier_maps_growth_and_checks_unedited_bytes():
    raw = data(140)
    sp = page_view(raw)
    sp.mem = [(44, 70, 0, 0)]
    out = bytearray(raw[:44] + data(30, 9) + raw[70:-4])
    so = page_view(out)
    so.mem = [(44, 74, 0, 0)]
    for a, b in [(24, 36), (76, 80)]:
        out[a:b] = data(b - a, a)
    se._check_page_bytes(sp, so, [0], {0})
    out[85] ^= 1
    with pytest.raises(se.Refused, match='byte 85'):
        se._check_page_bytes(sp, so, [0], {0})


@pytest.mark.parametrize('route', ['reflink', 'copy_file_range', 'copy'])
def test_clone_modes_preserve_exact_bytes(monkeypatch, tmp_path, route):
    import fcntl

    src, dst = tmp_path / 'raw-source', tmp_path / 'raw-copy'
    src.write_bytes(data(913))

    def ioctl(out_fd, request, in_fd):
        assert request == 0x40049409
        if route != 'reflink':
            raise OSError('unsupported')
        os.write(out_fd, os.read(in_fd, 1024))

    def copy_range(src_fd, dst_fd, length, src_off, dst_off):
        if src_off and route == 'copy':
            raise OSError('different filesystem')
        return os.pwrite(dst_fd, os.pread(src_fd, min(length, 100), src_off), dst_off)

    monkeypatch.setattr(fcntl, 'ioctl', ioctl)
    monkeypatch.setattr(os, 'copy_file_range', copy_range)
    assert se.clone_file(src, dst) == route
    assert dst.read_bytes() == src.read_bytes()


def test_pwrite_follows_fragmented_chain(monkeypatch):
    output = bytearray(data(48))
    before = bytes(output)

    def pwrite(fd, block, off):
        assert fd == 22
        output[off:off + len(block)] = block
        return len(block)

    monkeypatch.setattr(os, 'pwrite', pwrite)
    patch = data(10, 53)
    assert se._pwrite_stream(22, NS(ss=8, chain=[3, 0, 1]), 6, patch) == 10
    assert output == before[:8] + patch[2:] + before[16:38] + patch[:2] + before[40:]


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='Short pwrite silently drops bytes and reports full success')
def test_short_sector_write_does_not_silently_drop_bytes(monkeypatch):
    output = bytearray(data(16, 8))
    patch = data(8)

    def pwrite(fd, block, off):
        n = min(len(block), 3)
        output[off:off + n] = block[:n]
        return n

    monkeypatch.setattr(os, 'pwrite', pwrite)
    try:
        written = se._pwrite_stream(1, NS(ss=8, chain=[0]), 0, patch)
    except (OSError, se.Refused):
        return
    assert written == len(patch) and output[8:] == patch


def test_shift_with_zero_net_growth_rebuilds_patch_pages_only(monkeypatch):
    dependency(monkeypatch, 'ecc', parity=lambda raw, size: raw)
    s = se.Session.__new__(se.Session)
    s.sp = page_view(data(64896 * 2))
    s._built_mode = 'shift'
    # NOTE: page selection uses delta, not mode or a comparison to the source.
    unchanged = s.sp.payload(2, 1)
    assert [i for i, _ in s.new_stream_pages([(2, 1, unchanged)], 0)] == [0]


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='Net-zero shift skips intermediate pages whose offsets move')
def test_balanced_growth_and_shrink_still_rewrites_intermediate_pages(monkeypatch):
    dependency(monkeypatch, 'ecc', parity=lambda raw, size: raw)
    s = se.Session.__new__(se.Session)
    s.sp = page_view(data(64896 * 3))
    assert [p for p, _ in s.new_stream_pages(
        [(1, 1, data(2)), (64896 * 2 + 5, 2, data(1))], 0)] == [0, 1, 2]


@pytest.mark.parametrize('outcome', ['ok', 'verify-refuses', 'verify-crashes', 'skip',
                                     'source-modified', 'exists'])
def test_write_stages_before_commit(monkeypatch, tmp_path, outcome):
    src, dest = (str(tmp_path / name) for name in ('source-blob', 'dest-blob'))
    original = data(1024)
    with open(src, 'wb') as f:
        f.write(original)
    s = se.Session.__new__(se.Session)
    s.ctx = NS(path=src)
    s.sp = NS(ss=512, chain=[0])
    info = {'mode': 'shift'}
    patch = data(10, 6)
    patches = [(0, 10, patch)]
    s.build = lambda mode: (patches, 0, info)
    s.new_stream_pages = lambda p, d: [(0, patch)]

    def clone(src, tmp):
        with open(tmp, 'wb') as f:
            f.write(original)
        if outcome == 'source-modified':
            with open(src, 'ab') as f:
                f.write(data(1))
        return 'synthetic'

    def verify(sess, tmp, p, delta, pages):
        assert sess is s and p == patches and delta == 0 and pages == [0]
        assert not os.path.exists(dest)
        with open(tmp, 'rb') as f:
            assert f.read() == original[:512] + patch + original[522:]
        if outcome == 'verify-refuses':
            raise se.Refused('bad page')
        if outcome == 'verify-crashes':
            raise ValueError('bad page')
        if outcome == 'skip':
            pytest.fail('verify=False called verify_output')
        return {'readback': []}

    monkeypatch.setattr(se, 'clone_file', clone)
    monkeypatch.setattr(se, 'verify_output', verify)
    if outcome == 'exists':
        with open(dest, 'wb') as f:
            f.write(data(4))
    matches = {'exists': 'destination exists', 'verify-refuses': 'bad page',
               'verify-crashes': 'verify could not read', 'source-modified': 'source changed'}
    if outcome in matches:
        with pytest.raises(se.Refused, match=matches[outcome]):
            s.write(dest)
        assert os.path.exists(dest) == (outcome == 'exists')
    else:
        assert s.write(dest, verify=outcome != 'skip')['bytes_written'] == 10
        with open(dest, 'rb') as f:
            assert f.read() == original[:512] + patch + original[522:]
        # NOTE: verify=False commits without a verification report.
        assert ('verify' in info) == (outcome == 'ok')
    assert not list(tmp_path.glob('*.segpart*'))


def verification_case(monkeypatch, tmp_path):
    pytest.importorskip('numpy')
    raw = data(70)
    s, _ = session([raw, data(45, 2)])
    edited, _ = memory_part([data(70, 12), data(45, 2)])
    s._built_mode = 'fit'
    s.mhs = [16, 16]
    s.sp.ss, s.sp.chain = 512, [0]
    s.sp.page_len = lambda p: 512
    edited.page_len = s.sp.page_len
    edited.page_cap = lambda p: edited.plen
    edited.stored = lambda a, n: b''
    s.ctx.path = tmp_path / 'input-bytes'
    dest = tmp_path / 'output-bytes'
    s.ctx.path.write_bytes(data(1536))
    dest.write_bytes(data(1536))
    dependency(monkeypatch, 'ecc', check=lambda page: True)
    monkeypatch.setattr(se, 'SegPart', lambda *args: edited)
    s._replace(0, 70, data(70, 12))
    return s, edited, dest


@pytest.mark.parametrize('fault', ['none', 'size', 'external-sector', 'ecc',
                                  'count', 'dirty-raw', 'declared-span'])
def test_verification_layers(monkeypatch, tmp_path, fault):
    s, out, dest = verification_case(monkeypatch, tmp_path)
    messages = {'size': 'size differs', 'external-sector': 'outside the rewritten',
                'ecc': 'ECC wrong', 'count': 'member run changed',
                'dirty-raw': 'intended bytes', 'declared-span': 'outside the declared'}
    if fault == 'size':
        dest.write_bytes(data(17))
    elif fault == 'external-sector':
        buf = bytearray(dest.read_bytes())
        buf[1024] ^= 1
        dest.write_bytes(buf)
    elif fault == 'ecc':
        sys.modules['ecc'].check = lambda page: False
    elif fault == 'count':
        out.mem.pop()
    elif fault == 'dirty-raw':
        out.member_raw = lambda k: data(70)
    elif fault == 'declared-span':
        s.edits.clear()
        # Isolate verifier (5) from the dirty builder, which normally enforces spans.
        s.dirty_raws = lambda: {0: data(70, 12)}
    if fault == 'none':
        report = se.verify_output(s, dest, [], 0, [0])
        assert report['readback'] == []
        assert report['rewritten_sectors'] == 1
        assert report['changed_sectors'] == 0
    else:
        with pytest.raises(se.Refused, match=messages[fault]):
            se.verify_output(s, dest, [], 0, [0])


def rotation_readback(monkeypatch, tmp_path):
    s, out, dest = verification_case(monkeypatch, tmp_path)
    direction = [1., 0., 0.]
    s.expect = [(7, 'rotate', 90., {'log': [], 'original_direction': direction})]
    monkeypatch.setattr(se, 'occurrences_in', lambda sp, near, pats, workers: {pats[0]: [4]})

    def trace(output_session, eid):
        assert output_session.sp is out and eid == 7
        assert output_session.occ[eid] == [4]
        return 0, {}, [(0, 'FamilyInstance.m_RefDir', 20, 44, direction)], 56

    monkeypatch.setattr(se.Session, 'trace', trace)
    return s, dest


def test_rotate_readback_reports_actual_direction(monkeypatch, tmp_path):
    s, dest = rotation_readback(monkeypatch, tmp_path)
    # NOTE: a 90 degree rotation reports the original direction without rejecting it.
    assert se.verify_output(s, dest, [], 0, [0])['readback'] == [(7, 'rotate', [[1., 0., 0.]])]


@pytest.mark.xfail(strict=True, raises=pytest.fail.Exception,
                   reason='Rotation readback reports direction without checking expected value')
def test_rotate_readback_rejects_unrotated_direction(monkeypatch, tmp_path):
    s, dest = rotation_readback(monkeypatch, tmp_path)
    try:
        se.verify_output(s, dest, [], 0, [0])
    except se.Refused:
        return
    pytest.fail('unrotated direction accepted')


@pytest.mark.parametrize('parts,hits,eids,want', [
    (['A'], {}, [7], 'A'), (['A', 'B', 'bad'], {'B': {7, 8}}, [7, 8], 'B'),
    (['A', 'B'], {'A': {7}, 'B': {7}}, [7], '2 partitions'),
    (['A', 'B'], {}, [7], '0 partitions'),
    (['A', 'B'], {'A': {7}, 'B': {8}}, [7, 8], 'different partitions'),
])
def test_partition_selection(monkeypatch, parts, hits, eids, want):
    monkeypatch.setattr(se, 'Ctx', lambda path: NS(parts=parts))
    visited = []

    def session_factory(path, part, workers):
        visited.append(part)
        if part == 'bad':
            raise se.Refused('bad partition')

        def trace(eid):
            if eid not in hits.get(part, set()):
                raise se.Refused('missing element')
        return NS(trace=trace)

    monkeypatch.setattr(se, 'Session', session_factory)
    if want in parts:
        assert se.partition_of('memory', eids, workers=2) == want
    else:
        with pytest.raises(se.Refused, match=want):
            se.partition_of('memory', eids, workers=2)
    assert visited == (parts if len(parts) > 1 else [])


def test_apply_ops_selects_partition_and_reports_inflation(monkeypatch):
    ops = [dict(op='move', eid=8, dx=1, dy=2), dict(op='rotate', eid=3, deg=90)]
    calls = []
    edit_dependency(monkeypatch, validate_op=lambda op: op)
    monkeypatch.setattr(se, 'partition_of',
                        lambda path, eids, workers: calls.append((path, eids, workers)) or 'P')
    s = NS(J=NS(touched={0}), sp=NS(mem=[None, None]),
           move=lambda *args: calls.append(args), rotate=lambda *args: calls.append(args),
           write=lambda dest, mode: {'written': (dest, mode)})
    monkeypatch.setattr(se, 'Session',
                        lambda path, part, workers: calls.append((part, workers)) or s)
    result = se.apply_ops('memory', 'out', ops, 'fit', 2)
    assert calls == [('memory', [3, 8], 2), ('P', 2), (8, 1, 2, 0.), (3, 90)]
    assert result['written'] == ('out', 'fit')
    assert result['members_inflated'] == 1 and result['members_total'] == 2
    assert result['total_seconds'] >= 0


@pytest.mark.parametrize('offset', [0, 1])
def test_basic_file_info_utf16_alignments_and_unknown(monkeypatch, offset):
    header = data(offset) + 'Format: 2025\r\nWorksharing: Not enabled Username: x'.encode('utf-16le')
    streams = {'BasicFileInfo': header}
    dependency(monkeypatch, 'olefile', OleFileIO=lambda path: NS(
        openstream=lambda name: io.BytesIO(streams[name])))
    assert se.file_version('memory') == '2025'
    assert se.worksharing('memory') == 'Not enabled'
    streams['BasicFileInfo'] = data(20)
    assert se.worksharing('memory') is None
    with pytest.raises(se.Refused, match='cannot read'):
        se.file_version('memory')


@pytest.mark.parametrize('short', [False, True])
def test_group_and_option_reads_known_group_records(monkeypatch, short):
    tag_off = 12 if short else 16
    buf = bytearray(data(80))
    put(buf, 4, 'I', 8)
    put(buf, tag_off, 'H', 14)
    s, _ = session([buf])
    s.ctx.sch = NS(by={'ElementGroup': 2})
    s.known_ids = lambda: {8}
    monkeypatch.setattr(se, 'occurrences', lambda sp, pats, workers: {pats[0]: [tag_off]})
    s.trace = lambda eid: (40, {'fields': {'m_designOptionId': '42 2147483647 2147483648'}}, [], 60)

    def decode(i, use_short, trace):
        assert trace is False and i == 0 and use_short == short
        return {'class': 'ElementGroup', 'fields': {
            'm_id': 8, 'm_pElemIdsPairSet': [{'m_elementId': '7'}]}}, 32, []

    s._decode = decode
    assert se.group_and_option(s, [7, 8, 9]) == {
        7: ['design option 2147483647', 'design option 42', 'group 8'],
        8: ['design option 2147483647', 'design option 42', 'group 8'],
        9: ['design option 2147483647', 'design option 42'],
    }

    def unreadable(*args, **kwargs):
        raise ValueError('corrupt group')

    s._decode = unreadable
    # NOTE: a known group's decoder exception is swallowed.
    assert se.group_and_option(s, [7])[7] == ['design option 2147483647', 'design option 42']


def test_clean_marker_and_chunked_hash(monkeypatch, tmp_path):
    monkeypatch.delenv('SEGEDIT_CLEAN_DIR', raising=False)
    monkeypatch.setenv('XDG_CACHE_HOME', str(tmp_path))
    assert se._clean_dir() == str(tmp_path / 'rvtballet' / 'segclean')
    monkeypatch.setenv('SEGEDIT_CLEAN_DIR', str(tmp_path / 'markers'))
    source = tmp_path / 'blob'
    blob = data((1 << 22) + 13)
    source.write_bytes(blob)
    sha = hashlib.sha256(blob).hexdigest()
    assert se._sha256_file(source) == sha
    assert not se.clean_known(sha)
    se.clean_mark(sha, 'synthetic')
    assert se.clean_known(sha)
    marker = tmp_path / 'markers' / sha
    assert marker.read_text() == 'synthetic\n'
    assert list(marker.parent.iterdir()) == [marker]


@pytest.mark.parametrize('argv,status', [
    (['source'], 2),
    (['source', '-o', 'output', '--in-place'], 2),
    (['source', '--in-place', '--move', '7', '1', '2', '3'], 0),
    (['source', '-o', 'output', '--rotate', '7', '90', '--set-string',
      '7', '-4', 'hello', '--set-num', '7', 'Count', '3', '--kind', 'Int',
      '--mode', 'shift', '--workers', '2'], 0),
    (['source', '-o', 'reject'], 2),
])
def test_cli_routes_and_converts_options(monkeypatch, capsys, argv, status):
    def apply(path, dest, ops, mode, workers):
        if dest == 'reject':
            raise se.Refused('synthetic refusal')
        assert (path, dest, mode, workers) == ('source', 'output', 'shift', 2)
        assert ops == [dict(op='set_string', eid=7, pid=-4, value='hello'),
                       dict(op='rotate', eid=7, deg=90.),
                       dict(op='set_num', eid=7, param='Count', kind='Int', value=3)]
        return {'mode': mode}

    def inplace(path, ops, mode, workers):
        assert (path, mode, workers) == ('source', 'auto', None)
        assert ops == [dict(op='move', eid=7, dx=1., dy=2., dz=3.)]
        return {'mode': mode}

    monkeypatch.setattr(se, 'apply_ops', apply)
    monkeypatch.setattr(se, 'save_in_place', inplace)
    assert se.main(argv) == status
    out = capsys.readouterr().out
    if status == 0:
        report = json.loads(out)
        assert report['cpu'] >= 0 and report['maxrss_mb'] > 0
    elif 'reject' in argv:
        assert 'REFUSED: synthetic refusal (nothing written)' in out
    else:
        assert 'give exactly one' in out


@pytest.mark.parametrize('outcome', ['disabled', 'closed', 'workshared', 'conflict',
                                     'damage', 'full', 'cached', 'verify-refuses',
                                     'geo-check', 'geo-too-large', 'geo-risk', 'post-hash'])
def test_in_place_gates_and_transaction(monkeypatch, tmp_path, outcome):
    src = tmp_path / 'source-blob'
    original = data(1024)
    src.write_bytes(original)
    sha = hashlib.sha256(original).hexdigest()
    patch = data(6, 17)
    expected = original[:512] + patch + original[518:]
    calls = []
    monkeypatch.setenv('RVTBALLET_ALLOW_OVERWRITE', '0' if outcome == 'disabled' else '1')
    monkeypatch.setenv('SEGEDIT_CLEAN_DIR', str(tmp_path / 'markers'))
    monkeypatch.setenv('SEGEDIT_FULL_SOURCE_CHECK', '0')
    monkeypatch.setenv('SEGEDIT_DEPENDENTS_MAX_MB', '0' if outcome == 'geo-too-large' else '1')
    monkeypatch.setenv('RVTBALLET_ALLOW_GROUP_EDIT', '0')
    monkeypatch.setattr(se, 'file_version', lambda path: '2024')
    monkeypatch.setattr(se, 'worksharing',
                        lambda path: 'Enabled' if outcome == 'workshared' else 'Not enabled')
    edit_dependency(monkeypatch, validate_op=lambda op: op)
    dependency(monkeypatch, 'savegate')

    def gate(fmt, version, cfg):
        assert (fmt, version, cfg.allow_overwrite) == ('rvt', '2024', True)
        calls.append('gate')
        return outcome != 'closed'

    def restore(path, which):
        calls.append('restore')
        src.write_bytes(original)

    core = dependency(monkeypatch, 'savegate.core', Config=NS, gate_open=gate, _restore=restore)
    lock = NS(acquire=lambda: calls.append('lock'), release=lambda: calls.append('unlock'))

    def unchanged(path, fp, rehash):
        assert path == str(src)
        assert fp.sha256 == sha and fp.st_size == 1024
        calls.append(('unchanged', rehash))

    guard = dependency(monkeypatch, 'savegate.guard',
                       Fingerprint=lambda size, mtime, sha: NS(st_size=size, sha256=sha),
                       Lock=lambda path: lock, check_unchanged=unchanged)

    def commit(tmp, path, copy_mode_from):
        assert path == copy_mode_from == str(src)
        calls.append('commit')
        os.replace(tmp, path)
        if outcome == 'post-hash':
            src.write_bytes(original)

    atomic = dependency(monkeypatch, 'savegate.atomic', _temp_prefix=lambda path: 'test-',
                        sweep_own_temps=lambda path: calls.append('sweep'),
                        _step=lambda step: calls.append(step), commit_temp=commit)

    def make_backup(path, keep, minimum, fingerprint):
        assert (path, keep, minimum, fingerprint) == (str(src), 3, 0, sha)
        assert src.read_bytes() == original
        calls.append('backup')
        return 'synthetic backup'

    backup = dependency(monkeypatch, 'savegate.backup', make_backup=make_backup)
    assert se._savegate() == (core, guard, atomic, backup)

    def source_damage(buf):
        assert buf == original
        calls.append('source-check')
        return ['broken sector'] if outcome == 'damage' else ['the file has a note']

    dependency(monkeypatch, 'savegate.adapters', RvtAdapter=lambda: NS(source_damage=source_damage))
    if outcome == 'cached':
        se.clean_mark(sha, 'previously checked')

    def membership(buf, eids):
        assert (buf, eids) == (original, {7})
        calls.append('dependents')
        return {7: ['hosted child']} if outcome == 'geo-risk' else {}

    dependency(monkeypatch, 'rvtballet.save', membership=membership,
               risky_membership=lambda memberships, ops: memberships)
    s = NS(sp=NS(ss=512, chain=[0]),
           build=lambda mode: ([(0, 6, patch)], 0, {'mode': mode}),
           new_stream_pages=lambda patches, delta: [(0, patch)],
           rotate=lambda *args: calls.append(('rotate', args)),
           set_string_pid=lambda *args: calls.append(('set_string', args)))
    monkeypatch.setattr(se, 'partition_of', lambda *args: 'P')
    monkeypatch.setattr(se, 'Session', lambda *args, **kwargs: s)
    monkeypatch.setattr(se, 'group_and_option', lambda *args: {})

    def verify(sess, tmp, patches, delta, pages):
        assert (sess, pages) == (s, [0])
        assert os.path.dirname(tmp) == str(tmp_path)
        with open(tmp, 'rb') as f:
            assert f.read() == expected
        assert src.read_bytes() == original
        calls.append('verify')
        if outcome == 'verify-refuses':
            raise se.Refused('bad page')
        return {'passed': True}

    monkeypatch.setattr(se, 'verify_output', verify)
    op = (dict(op='rotate', eid=7, deg=90) if outcome.startswith('geo-')
          else dict(op='set_string', eid=7, pid=-1, value='new'))
    messages = {'disabled': 'overwrite is disabled', 'closed': 'gate is closed',
                'workshared': 'workshared', 'conflict': 'content hash differs',
                'damage': 'broken sector', 'verify-refuses': 'bad page',
                'geo-too-large': 'above 0 MB', 'geo-risk': 'hosted child',
                'post-hash': 'restored from its backup'}
    if outcome in messages:
        with pytest.raises(se.Refused, match=messages[outcome]):
            se.save_in_place(src, [op], keep=3,
                             expect_sha='old digest' if outcome == 'conflict' else sha)
        assert src.read_bytes() == original
        assert ('commit' in calls) == (outcome == 'post-hash')
    else:
        # NOTE: safe geometry can commit after the dependents check.
        info = se.save_in_place(src, [op], keep=3, expect_sha=sha)
        assert src.read_bytes() == expected
        assert info['sha256'] == hashlib.sha256(expected).hexdigest()
        assert info['source_check'].startswith('cached' if outcome == 'cached' else 'full')
        assert se.clean_known(info['sha256'])
        assert info['pages'] == [0] and info['bytes_written'] == 6
        assert calls[-10:] == ['lock', 'sweep', ('unchanged', False), 'tmp_written',
                              'verify', ('unchanged', True), 'backup',
                              ('unchanged', False), 'commit', 'unlock']
    if outcome in ('verify-refuses', 'post-hash'):
        assert calls[-1] == 'unlock'
    assert ('source-check' in calls) == (outcome in {
        'full', 'damage', 'geo-check', 'post-hash', 'verify-refuses'})
    assert ('dependents' in calls) == (outcome in {'geo-check', 'geo-risk'})
    assert not list(tmp_path.glob('*.sgtmp'))


@pytest.mark.parametrize('branch', ['disabled', 'unsupported', 'refused', 'copy', 'overwrite'])
def test_product_hook_gates_fingerprint_result_and_edit_lifecycle(monkeypatch, tmp_path, branch):
    monkeypatch.setenv('RVTBALLET_SEGEDIT', 'true' if branch == 'disabled' else '1')
    src, dst = [str(tmp_path / n) for n in ('source-blob', 'dest-blob')]
    blob = data(62)
    digest = hashlib.sha256(blob).hexdigest()
    for name in (src, dst):
        with open(name, 'wb') as f:
            f.write(blob)
    calls = []
    op = dict(op='set_string', eid=7, pid=-1, value='new',
              kind='bad' if branch == 'unsupported' else 'AString')
    pending = [op]
    ss = NS(edits=lambda mid: NS(ops=pending),
            doc=lambda mid, path: NS(path=src, fingerprint=NS(sha256='load hash')),
            close=lambda mid: calls.append(('close', mid)))
    dependency(monkeypatch, 'rvtballet.edit', compose=lambda ops: ops)
    dependency(monkeypatch, 'rvtballet.editstore',
               sync=lambda *args: calls.append(('sync', args)))
    dependency(monkeypatch, 'rvtballet.save',
               _cloud_gate=lambda *args: calls.append(('cloud', args)),
               _network_gate=lambda path: calls.append(('network', path)),
               check_dest=lambda *args: calls.append(('dest', args)),
               noop_numeric_warnings=lambda ops: ['synthetic warning'])
    monkeypatch.setattr(se, 'file_version', lambda path: '2025')

    def overwrite(path, ops, force, expect_sha):
        assert (path, ops, force, expect_sha) == (src, [op], True, 'load hash')
        if branch == 'refused':
            raise se.Refused('synthetic refusal')
        return {'sha256': digest, 'backup': 'backup', 'version': '2024', 'mode': 'shift'}

    def copy(path, dest, ops):
        assert (path, dest, ops) == (src, dst, [op])
        return {'mode': 'fit'}

    monkeypatch.setattr(se, 'save_in_place', overwrite)
    monkeypatch.setattr(se, 'apply_ops', copy)
    result = se.product_save(ss, 'mid', src, dst if branch == 'copy' else None, force=True)
    if branch in ('disabled', 'unsupported', 'refused'):
        assert result is None and pending == [op]
        if branch != 'disabled':
            assert ss.segedit_fallback['mid'] == (
                'synthetic refusal' if branch == 'refused' else 'op not handled by the segment writer')
    else:
        assert result['ok'] and result['writer'] == 'segedit'
        assert result['size'] == len(blob) and result['sha256'] == digest[:12]
        assert result['warnings'] == ['synthetic warning']
        if branch == 'overwrite':
            assert result['version'] == '2024' and result['backup'] == 'backup'
            assert pending == []
            assert calls == [('cloud', (src,)), ('network', src),
                             ('sync', (src, [], None)), ('close', 'mid')]
        else:
            assert result['version'] == '2025' and result['backup'] is None
            assert pending == [op]
            assert calls == [('cloud', (src, dst)), ('dest', (dst, src))]


def test_large_scan_selects_bounded_fork_pool(monkeypatch):
    members = [data(32, k) for k in range(401)]
    pat = members[65][8:16]
    sp = NS(path='memory', meta=lambda: {}, mem=members, member_raw=members.__getitem__,
            offs=list(range(0, 32 * 402, 32)))
    monkeypatch.setattr(se.SegPart, 'light', lambda path, meta: sp)
    monkeypatch.setattr(os, 'cpu_count', lambda: 64)
    calls = []

    class Pool:
        def __init__(self, workers):
            calls.append(workers)

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            pass

        def map(self, fn, chunks):
            assert [k for ks, _ in chunks for k in ks] == list(range(401))
            assert max(len(ks) for ks, _ in chunks) == 9
            return [fn(chunk) for chunk in chunks]

    dependency(monkeypatch, 'multiprocessing',
               get_context=lambda method: calls.append(method) or NS(Pool=Pool))
    assert se.occurrences(sp, [pat]) == {pat: [65 * 32 + 8]}
    assert calls == ['fork', 12]


def test_fit_updates_x2_without_moving_member_when_raw_size_changes(monkeypatch):
    raw = data(48)
    s, buf = session([raw])
    s._year = 2025
    s._replace(14, 1, data(2, 40))
    pos, end, _, _ = s.sp.mem[0]
    replacement = s.dirty_raws()[0]

    def encode(raw, header, budget):
        assert raw == replacement and budget == end - pos - 18
        # This probe isolates frame handling from the external fit compressor.
        return bytes(buf[pos:end])

    dependency(monkeypatch, 'rvtw', gz_member=encode)
    patches, delta, _ = s.build('fit')
    assert delta == 0
    # NOTE: fixed compressed size does not imply unchanged X2.
    assert patches[0] == (24, 12, struct.pack('<III', 0, end - pos + 8, 49))


def corrupt_frame_case(monkeypatch, tmp_path):
    output, buf = memory_part([data(70, 12), data(45, 2)])
    s, _, dest = verification_case(monkeypatch, tmp_path)
    put(buf, 32, 'I', 0xffffffff)
    output._walk()
    output.page_len = s.sp.page_len
    output.page_cap = lambda p: output.plen
    output.stored = lambda a, n: b''
    monkeypatch.setattr(se, 'SegPart', lambda *args: output)
    return s, dest


def test_verifier_actual_dirty_frame_allowlist(monkeypatch, tmp_path):
    s, dest = corrupt_frame_case(monkeypatch, tmp_path)
    # NOTE: X2 is allowlisted but its intended value is not verified on readback.
    assert se.verify_output(s, dest, [], 0, [0])['readback'] == []


@pytest.mark.xfail(strict=True, raises=pytest.fail.Exception,
                   reason='Dirty frame X2 is allowlisted without validation')
def test_verifier_refuses_corrupt_dirty_x2(monkeypatch, tmp_path):
    s, dest = corrupt_frame_case(monkeypatch, tmp_path)
    try:
        se.verify_output(s, dest, [], 0, [0])
    except se.Refused:
        return
    pytest.fail('dirty frame with impossible X2 accepted')


@pytest.mark.xfail(strict=True, raises=pytest.fail.Exception,
                   reason='Undecodable known group can silently hide membership')
def test_unreadable_known_group_is_not_reported_as_no_membership(monkeypatch):
    s, _ = session([struct.pack('<IIIIH', 0, 8, 0, 0, 14) + data(30)])
    s.ctx.sch = NS(by={'ElementGroup': 2})
    s.known_ids = lambda: {8}
    monkeypatch.setattr(se, 'occurrences', lambda sp, pats, workers: {pats[0]: [16]})
    s.trace = lambda eid: (20, {'fields': {}}, [], 40)

    def decode(*args, **kwargs):
        raise ValueError('unreadable group record')

    s._decode = decode
    try:
        se.group_and_option(s, [7])
    except se.Refused:
        return
    pytest.fail('unreadable group reported as no membership')


@pytest.mark.parametrize('kind', ['astr', 'num', 'move'])
@pytest.mark.parametrize('matches', [True, False])
def test_verifier_reads_typed_values_from_output(monkeypatch, tmp_path, kind, matches):
    s, out, dest = verification_case(monkeypatch, tmp_path)
    eid, pid, pos = 7, -2, 20
    edit_dependency(monkeypatch)
    raw = bytearray(out.member_raw(0))
    if kind == 'move':
        field = 'FamilyInstance.m_instOrigin'
        put(raw, pos, '3d', 4, 6, 8)
        log = [(0, field, pos, pos + 24, None)]
        expected = (4., 6., 8.)
        template = {'log': [(field, 0, 24, None)], 'rec': struct.pack('<3d', 1, 2, 3)}
        s.expect = [(eid, kind, (3., 4., 5. if matches else 6.), template)]
    else:
        param_kind = 'AString' if kind == 'astr' else 'Int'
        name = 'ParamValue%s.' % param_kind
        expected = 'new' if kind == 'astr' else -17
        value = struct.pack('<I', 3) + 'new'.encode('utf-16le') if kind == 'astr' else struct.pack('<i', -17)
        raw[pos:pos + len(value)] = value
        log = [(0, name + 'm_paramId', pos - 4, pos, str(pid)),
               (0, name + 'm_value', pos, pos + len(value), expected)]
        s.expect = [(eid, kind, pid if kind == 'astr' else (param_kind, pid),
                     expected if matches else 'wrong')]
    out.member_raw = lambda k: bytes(raw) if k == 0 else data(45, 2)
    s.edits = [(0, 70, bytes(raw), 'full span')]
    monkeypatch.setattr(se, 'occurrences_in', lambda sp, near, pats, workers: {pats[0]: [4]})
    monkeypatch.setattr(se.Session, 'trace', lambda self, eid: (0, {}, log, 60))
    if matches:
        assert se.verify_output(s, dest, [], 0, [0])['readback'] == [(eid, kind, expected)]
    else:
        with pytest.raises(se.Refused, match='reads back|origin'):
            se.verify_output(s, dest, [], 0, [0])


def test_page_byte_verifier_catches_untouched_member_continuation():
    raw = data(64896 + 180)
    buf = bytearray(raw)
    sp, so = page_view(raw), page_view(buf)
    sp.mem = so.mem = [(44, 64896 + 18, 0, 0),
                       (64896 + 50, 64896 + 100, 0, 0)]
    buf[64896 + 1] ^= 1
    # NOTE: the current exhaustive page comparison catches this old fault shape.
    with pytest.raises(se.Refused, match='page 1 byte 1'):
        se._check_page_bytes(sp, so, [1], {1})


def test_first_frame_length_is_discovered_from_magic():
    sp, buf = memory_part([data(40)])
    extra = data(7, 11)
    buf[:0] = extra
    sp.plen = len(buf)
    sp._walk()
    # NOTE: the seven extra prefix bytes move the inferred head length to 51.
    assert sp.st0 == 51
    assert sp.frame_before(0) == (0, buf[:51])
    assert sp.member_raw(0) == data(40)


def invalid_record_chain():
    raw = bytearray(data(40))
    put(raw, 8, 'I', 1000)
    s, buf = session([raw])
    put(buf, 24, 'III', 1, s.sp.mem[0][3], 24)
    return s, raw


def test_same_size_frame_check_uses_arithmetic_only():
    s, raw = invalid_record_chain()
    # NOTE: X2 arithmetic passes although the first link leaves the member.
    assert s._frame_fields(0, raw) == (1, 24)
    with pytest.raises(se.Refused, match='does not reproduce'):
        s._frame_fields(0, raw + data(1))


def test_verify_page_bytes_requires_zero_padding_after_shrink():
    raw = data(120)
    buf = bytearray(raw[:44] + data(22, 19) + raw[70:] + bytes(4))
    sp, so = page_view(raw), page_view(buf)
    sp.mem = [(44, 70, 0, 0)]
    so.mem = [(44, 66, 0, 0)]
    se._check_page_bytes(sp, so, [0], {0})
    buf[-1] ^= 1
    with pytest.raises(se.Refused, match='byte 119'):
        se._check_page_bytes(sp, so, [0], {0})


@pytest.mark.xfail(strict=True, raises=pytest.fail.Exception,
                   reason='Equal-size edits skip the record-chain walk')
def test_same_size_frame_check_refuses_invalid_record_chain():
    s, raw = invalid_record_chain()
    try:
        s._frame_fields(0, raw)
    except se.Refused:
        return
    pytest.fail('invalid input record chain accepted')
