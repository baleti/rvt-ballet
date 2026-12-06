"""Exercise segedit's refusals with seeded payloads and boundary doubles."""
import copy
import io
import os
import random
import re
import struct
import sys
from types import SimpleNamespace as NS
import zlib

import pytest

from rvtballet import segedit as seg


class EditError(Exception):
    pass


def sample(n, seed=209):
    return random.Random(seed).randbytes(n)


def fail(error, message):
    def reject(*args, **kwargs):
        raise error(message)
    return reject


def refused(message):
    return pytest.raises(seg.Refused, match=re.escape(message))


@pytest.fixture(autouse=True)
def isolate(monkeypatch):
    monkeypatch.setattr(sys, 'path', list(sys.path))
    monkeypatch.setattr(seg, '_paths', lambda: None)


@pytest.fixture
def source(tmp_path):
    path = tmp_path / 'source.synthetic'
    path.write_bytes(sample(512))
    return path


def snapshot(root):
    return {p.relative_to(root): p.read_bytes() if p.is_file() else None
            for p in root.rglob('*')}


@pytest.fixture
def unchanged(tmp_path, source):
    before = snapshot(tmp_path)

    def check():
        assert snapshot(tmp_path) == before

    return check


@pytest.fixture
def edit(monkeypatch):
    api = NS(EditError=EditError, _eid_val=int, _pid_for=lambda name: [7, 8],
             _value_entry=lambda log, kind, entry: log[-1],
             _check_text=lambda value: None, _check_wall_height_pid=lambda *a: None,
             MOVE_VM_VERIFIED={'FamilyInstance'})
    monkeypatch.setitem(sys.modules, 'rvtballet.edit', api)
    return api


def part(raws):
    return NS(mem=[(44 + 100*k, 84 + 100*k, len(raw), 48)
                   for k, raw in enumerate(raws)],
              offs=[0] + [sum(map(len, raws[:k+1])) for k in range(len(raws))],
              jlen=sum(map(len, raws)), member_raw=raws.__getitem__,
              name='Partitions/0')


@pytest.fixture
def session(source):
    s = seg.Session.__new__(seg.Session)
    s.ctx = NS(path=str(source), W=4, hs=16, IDF='<I', EHT=struct.pack('<H', 13),
               cls=[None]*3, etags={12}, dec=NS())
    s.sp = part([sample(64), sample(64, 210)])
    s.J = seg.Joined(s.sp)
    s.pn = s.sp.name
    s.firstrec, s.mhs, s.workers = 0, [16, 16], 1
    s.edits, s.touched, s.occ, s.expect = [], set(), {}, []
    return s


def segment(raw):
    prefix = bytearray(sample(44))
    encoder = zlib.compressobj(wbits=-15)
    body = encoder.compress(raw) + encoder.flush()
    gz = seg.GZ + struct.pack('<IBB', 0, 0, 11) + body
    gz += struct.pack('<II', zlib.crc32(raw), len(raw))
    stored = len(gz) + 8
    struct.pack_into('<III', prefix, 24, 0, stored, len(raw))
    footer = bytearray(sample(8, 211))
    struct.pack_into('<I', footer, 2, stored)
    return prefix + gz + footer


@pytest.mark.parametrize('case,message', [
    ('mini', 'is a mini stream'),
    ('chain', 'sector chain of Partitions/0 is shorter'),
    ('magic', 'no gzip member at the start'),
    ('length', 'no members'),
    ('footer', 'segment footer of member 0 disagrees'),
    ('header', 'unexpected gzip header'),
    ('crc', 'damaged (CRC/ISIZE/length)'),
])
def test_segment_refusals(tmp_path, monkeypatch, case, message):
    data = segment(sample(64))
    size = len(data)
    if case == 'magic':
        data[44] ^= 1
    elif case == 'length':
        struct.pack_into('<I', data, 28, 25)
    elif case == 'footer':
        data[-6] ^= 1
    elif case == 'header':
        data[48] ^= 1
    elif case == 'crc':
        data[-16] ^= 1
    # A single sector with a directory/FAT double. SegPart reads real bytes
    # through pread and walks the real segment framing.
    src = tmp_path / 'sector.synthetic'
    src.write_bytes(sample(512) + data + sample(512 - size))
    before = snapshot(tmp_path)
    directory = NS(size=size, isectStart=0)
    ole = NS(direntries=[directory], _find=lambda name: 0, sectorsize=512,
             minisectorcutoff=size + (case == 'mini'), fat=[] if case == 'chain' else [-2])
    monkeypatch.setitem(sys.modules, 'olefile', NS())
    monkeypatch.setitem(sys.modules, 'ecc', NS(data_capacity=lambda n: n))
    with refused(message):
        reader = seg.SegPart(src, 'Partitions/0', ole)
        with reader.fp:
            reader.member_raw(0)
    assert snapshot(tmp_path) == before


def test_context_schema_load_failure(monkeypatch, source, unchanged):
    ole = NS(openstream=lambda name: io.BytesIO(sample(16)), listdir=lambda **kw: [])
    modules = {
        'olefile': NS(OleFileIO=lambda path: ole),
        'rvtfmt': NS(inflate_stream=lambda data: (None, data)),
        'fmt_parser': NS(parse=lambda data: ([], None)),
        'rvt_scan': NS(id_size=lambda cls: 4),
        'rvt_decode': NS(Schema=lambda cls: NS(by={'ElementHeader': 0}),
                         Dec=lambda *a, **kw: NS()),
        'rvt_inventory': NS(element_tags=lambda cls: set()),
        'rvt_es': NS(load=fail(OSError, 'schema unreadable')),
    }
    for name, module in modules.items():
        monkeypatch.setitem(sys.modules, name, module)
    assert seg.Ctx(source).dec.es_schemas == {}
    unchanged()


def test_session_partition_and_legacy(monkeypatch, session, unchanged):
    ctx = session.ctx
    ctx.parts = ['Partitions/0', 'Partitions/1']
    ctx.o = None
    monkeypatch.setattr(seg, 'Ctx', lambda path: ctx)
    with refused('file has 2 partitions'):
        seg.Session(ctx.path)
    frame = bytearray(sample(44))
    struct.pack_into('<III', frame, 24, 1, 0, 2)
    session.sp.frame_before = lambda k: (0, frame if k == 0 else frame[12:])
    monkeypatch.setattr(seg, 'SegPart', lambda *a: session.sp)
    with refused('legacy member layout'):
        seg.Session(ctx.path, part=ctx.parts[0])
    unchanged()


def test_missing_version(monkeypatch, session, unchanged):
    ole = NS(openstream=lambda name: io.BytesIO(sample(64)))
    monkeypatch.setitem(sys.modules, 'olefile', NS(OleFileIO=lambda path: ole))
    with refused('cannot read the Revit version'):
        seg.file_version(session.ctx.path)
    assert session.year() is None
    unchanged()


def test_decode_retries_short_window(monkeypatch, session, unchanged):
    monkeypatch.setattr(seg, 'WIN', 32)
    windows = []

    def record(window, i, short):
        windows.append(len(window))
        return {}, 30

    session.ctx.dec.record = record
    assert session._decode(0, True) == ({}, 30, [])
    assert windows == [32, 128]
    unchanged()


def test_trace_skips_decoder_error(session, unchanged):
    raw = bytearray(sample(64))
    struct.pack_into('<IH', raw, 12, 0, 12)
    session.J = seg.Joined(part([bytes(raw)]))
    session.occ[7] = [4]
    session.ctx.dec.record = fail(OSError, 'decoder read failed')
    with pytest.raises(OSError, match='decoder read failed'):
        session._decode(0, False)
    with refused('element 7: no decodable record'):
        session.trace(7)
    unchanged()


@pytest.mark.parametrize('header,message', [
    (False, 'no element header'), (True, 'no zone record'),
])
def test_template_missing_records(session, unchanged, header, message):
    raw = bytearray(sample(64))
    if header:
        raw[28:30] = session.ctx.EHT
    session.J = seg.Joined(part([bytes(raw)]))
    session.occ[7] = [4, 20]
    session.trace = lambda eid: (0, {}, [], 16)
    with refused(message):
        session.template(7)
    unchanged()


@pytest.mark.parametrize('case,message', [
    ('string-missing', 'string parameter 7 not stored'),
    ('string-expect', 'parameter is not the expected'),
    ('string-crossing', 'size-changing edit of a record that spans members'),
    ('num-candidates', '0 candidate ids stored as Double'),
    ('num-wall', 'wall height restricted'),
    ('num-size', 'value size mismatch'),
    ('num-missing', 'param 7 (Double) not stored'),
    ('resolve', '0 candidate ids stored as AString'),
])
def test_parameter_refusals(session, edit, unchanged, case, message):
    kind = 'AString' if case.startswith('string') else 'Double'
    raw = bytearray(sample(64))
    text = chr(random.Random(209).randrange(65, 91))
    raw[24:30] = struct.pack('<I', 1) + text.encode('utf-16le')
    session.sp = part([bytes(raw), sample(64, 210)])
    session.J = seg.Joined(session.sp)
    log = [(None, 'ParamValue%s.m_paramId' % kind, 20, 24, 7),
           (None, 'value', 24, 30, text)]
    if case in {'string-missing', 'num-missing', 'num-candidates', 'resolve'}:
        log = []
    session.trace = lambda eid: (0, {'short': False}, log, 80)
    if case == 'num-wall':
        edit._check_wall_height_pid = fail(EditError, message)
    op = dict(eid=7, kind='Double', pid=None if case == 'num-candidates' else 7,
              pids=[7, 8], value=1.25)
    before = copy.deepcopy(op)
    with refused(message):
        if case.startswith('string'):
            session.set_string_pid(7, 7, text * 2, expect='old' if case == 'string-expect' else None)
        elif case == 'resolve':
            session.resolve_pid(7, 'name')
        else:
            session.set_num(op)
    assert op == before
    unchanged()


@pytest.mark.parametrize('case,message', [
    ('pinned', 'is pinned'), ('curve', 'curve-located'),
    ('origin', 'Trf.m_or is (0,0,0)'), ('dimension', 'is a dimension'),
    ('unverified', 'move not VM-verified'), ('rotate-class', 'FamilyInstance move/rotate only'),
    ('shift', 'unsupported shift'), ('rotate', 'rotate:'),
    ('rotate-key', 'rotate:'), ('size', 'size-changing geometry edit'),
    ('missing', 'zone item not found'), ('duplicate', 'zone item not unique'),
])
def test_geometry_refusals(session, edit, unchanged, case, message):
    raw = bytearray(sample(64))
    raw[0] |= 1
    struct.pack_into('<3d', raw, 8, 0, 0, 0)
    raw[52:56] = raw[44:48]
    session.sp = part([bytes(raw)])
    session.J = seg.Joined(session.sp)
    names = {'pinned': ('Element.m_locked', 0, 1),
             'curve': ('FamInstCurveDriver.data', 0, 1),
             'origin': ('Trf.m_or', 8, 32)}
    cls = {'dimension': 'LinearDimString', 'unverified': 'Wall',
           'rotate-class': 'Wall'}.get(case, 'FamilyInstance')
    log = [(None, *names[case], None)] if case in names else []
    template = dict(_rlog=log, cls=cls, rec=bytes(raw[:8]), hdr=bytes(raw[32:40]),
                    item=bytes(raw[44:48]), _i=0, _q=8, _hk=32, _zone=[])
    session.template = lambda eid: template
    session.occ[7] = [44, 52] if case == 'duplicate' else []
    shifted = lambda *a: (template['hdr'], template['rec'], template['item'], 0)
    if case == 'shift':
        shifted = fail(NotImplementedError, message)
    elif case == 'size':
        shifted = lambda *a: (template['hdr'], template['rec'] + sample(1), template['item'], 0)
    rotated = fail(KeyError if case == 'rotate-key' else NotImplementedError, 'unsupported rotation')
    session._fake_edit = lambda: (NS(Edit=NS(_shifted=shifted, _rotated=rotated)), None)
    before = copy.deepcopy(template)
    with refused(message):
        if case.startswith('rotate'):
            session.rotate(7, 90)
        else:
            session.move(7, 1, 2)
    assert template == before
    unchanged()


@pytest.mark.parametrize('case,message', [
    ('overlap', 'overlapping edits'), ('crossing', 'crosses the boundary'),
    ('year', 'fit layout refused for Revit 2020'),
    ('x2', 'stored X2'), ('x1', 'does not reproduce the stored X1'),
    ('records', 'record count would change'), ('limit', 'member size limit'),
    ('wrong-size', 'exact-size encoding failed'),
    ('fit', 'does not fit its original compressed size'),
    ('auto-other', 'exact-size encoding failed'), ('auto-fallback', None),
])
def test_build_refusals(monkeypatch, session, unchanged, case, message):
    s = session
    frame = bytearray(sample(44))
    raw = bytearray(sample(64))
    struct.pack_into('<I', raw, 8, 80)
    x1 = int(case == 'x1')
    x2 = 64 - 16*x1 + (case == 'x2')
    struct.pack_into('<III', frame, 24, x1, 48, x2)
    s.sp = part([bytes(raw), sample(64, 210)])
    s.J = seg.Joined(s.sp)
    s.sp.frame_before = lambda k: (0, frame)
    s.sp.frame_after = lambda k: (84, sample(8))
    s.sp.payload = lambda a, n: sample(n)
    s._year = 2020 if case == 'year' else 2024
    size = 1
    replacement = bytes([raw[0] ^ 1])
    if case == 'overlap':
        s.edits.append((0, 2, sample(2), 'first'))
    elif case == 'crossing':
        size = 65
    elif case == 'x1':
        replacement = sample(2)
    elif case == 'records':
        size, replacement = 64, bytes(65)
    elif case == 'limit':
        size, replacement = 64, bytes(raw) + sample(131008)
        replacement = replacement[:8] + struct.pack("<I", 131072) + replacement[12:]
    s.edits.append((0, size, replacement, case))

    def gzip_member(data, header, target):
        if target is not None and case in {'fit', 'auto-fallback'}:
            raise ValueError('deflate too large')
        return sample(39 if target is not None else 40)

    monkeypatch.setitem(sys.modules, 'rvtw', NS(gz_member=gzip_member))
    mode = 'auto' if case.startswith('auto-') else 'fit'
    before = list(s.edits)
    if message is None:
        _, _, info = s.build(mode)
        assert info['mode'] == 'shift'
        assert 'does not fit its original compressed size' in info['fallback']
    else:
        with refused(message):
            s.build(mode)
    assert s.edits == before
    unchanged()


def test_stream_growth_refused(monkeypatch, session, unchanged):
    monkeypatch.setitem(sys.modules, 'ecc', NS())
    session.sp.plen = 64
    session.sp.payload = lambda a, n: sample(n)
    patches = [(0, 1, sample(2))]
    with refused('no zero pad to consume'):
        list(session.new_stream_pages(patches, 1))
    assert patches == [(0, 1, sample(2))]
    unchanged()


@pytest.fixture
def writer(monkeypatch, session):
    session.build = lambda mode: ([(0, 1, sample(1))], 0, {})
    session.new_stream_pages = lambda *a: iter([(0, sample(16, 210))])
    session.sp.ss, session.sp.chain = 128, [0]

    def clone(src, dst):
        with open(src, 'rb') as inp, open(dst, 'wb') as out:
            out.write(inp.read())
        return 'copy'

    monkeypatch.setattr(seg, 'clone_file', clone)
    monkeypatch.setattr(seg, 'verify_output', lambda *a: {})
    return session


@pytest.mark.parametrize('case', ['exists', 'same', 'refused', 'verify-io', 'interrupt',
                                  'pwrite', 'changed', 'replace'])
def test_write_cleanup(monkeypatch, writer, tmp_path, source, case):
    dest = tmp_path / 'out.synthetic'
    error, message = seg.Refused, 'destination exists'
    if case == 'exists':
        dest.write_bytes(sample(12, 210))
    elif case == 'same':
        # NOTE: an existing source hits the destination-exists guard first.
        dest = source
    elif case == 'refused':
        message = 'verify refused'
        monkeypatch.setattr(seg, 'verify_output', fail(error, message))
    elif case == 'verify-io':
        message = 'verify could not read the output (PermissionError: read denied)'
        monkeypatch.setattr(seg, 'verify_output', fail(PermissionError, 'read denied'))
    elif case == 'interrupt':
        error, message = KeyboardInterrupt, 'interrupted verification'
        monkeypatch.setattr(seg, 'verify_output', fail(error, message))
    elif case == 'pwrite':
        error, message = OSError, 'sector write failed'
        monkeypatch.setattr(seg.os, 'pwrite', fail(error, message))
    elif case == 'replace':
        error, message = PermissionError, 'rename denied'
        monkeypatch.setattr(seg.os, 'replace', fail(error, message))
    elif case == 'changed':
        message = 'the source changed during the save'
        stat = os.stat
        changed = False

        def stat_source(path, *a, **kw):
            st = stat(path, *a, **kw)
            if changed and path == str(source):
                return NS(st_size=st.st_size, st_mtime_ns=st.st_mtime_ns + 1)
            return st

        def verify(*args):
            nonlocal changed
            changed = True
            return {}

        monkeypatch.setattr(seg.os, 'stat', stat_source)
        monkeypatch.setattr(seg, 'verify_output', verify)

    before = snapshot(tmp_path)
    with pytest.raises(error, match=re.escape(message)):
        writer.write(str(dest), fsync=False)
    assert snapshot(tmp_path) == before


@pytest.mark.parametrize('short', [False, True])
def test_clone_fallback_and_short_copy(monkeypatch, tmp_path, source, unchanged, short):
    import fcntl
    import shutil

    dest = tmp_path / 'copy.synthetic'
    monkeypatch.setattr(fcntl, 'ioctl', fail(OSError, 'no reflink'))
    calls = []

    def copy_range(*args):
        calls.append('range')
        return 0

    monkeypatch.setattr(os, 'copy_file_range', copy_range)
    # The direct clone API leaves its destination on failure. Run it through
    # the writer's cleanup boundary for the short-copy case.
    if short:
        monkeypatch.setattr(shutil, 'copyfileobj', lambda fi, fo, n: fo.write(fi.read(1)))
        s = seg.Session.__new__(seg.Session)
        s.ctx = NS(path=str(source))
        s.build = lambda mode: ([], 0, {})
        s.new_stream_pages = lambda *a: iter(())
        with pytest.raises(OSError, match='short copy'):
            s.write(str(dest), fsync=False)
    else:
        assert seg.clone_file(source, dest) == 'copy'
        assert dest.read_bytes() == source.read_bytes() == sample(512)
        dest.unlink()
    assert calls == ['range']
    unchanged()


@pytest.mark.parametrize('case,message', [
    ('none', 'decodable records in 0 partitions'),
    ('multiple', 'decodable records in 2 partitions'),
    ('split', 'edited elements live in different partitions'),
])
def test_partition_discovery(monkeypatch, source, unchanged, case, message):
    parts = ['Partitions/0', 'Partitions/1']
    monkeypatch.setattr(seg, 'Ctx', lambda path: NS(parts=parts))
    attempts = []

    def session(path, part, workers):
        attempts.append(part)
        if case == 'none' and part == parts[0]:
            raise seg.Refused('cannot open partition')

        def trace(eid):
            if case == 'none' or (case == 'split' and part != parts[eid - 7]):
                raise seg.Refused('record unavailable')

        return NS(trace=trace)

    monkeypatch.setattr(seg, 'Session', session)
    eids = [7, 8]
    with refused(message):
        seg.partition_of(source, eids)
    assert attempts == parts
    assert eids == [7, 8]
    unchanged()


def test_group_absent_from_schema(session, unchanged):
    session.ctx.sch = NS(by={})
    session.trace = lambda eid: (0, {'fields': {}}, [], 0)
    assert seg.group_and_option(session, [7]) == {}
    unchanged()


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='Group decode failure silently clears membership')
def test_group_decode_failure_refuses(monkeypatch, session, unchanged):
    session.ctx.sch = NS(by={'ElementGroup': 0})
    session.known_ids = lambda: {7}
    raw = bytearray(sample(64))
    struct.pack_into('<I', raw, 4, 7)
    session.J = seg.Joined(part([bytes(raw)]))
    monkeypatch.setattr(seg, 'occurrences', lambda sp, pats, workers: {pats[0]: [16]})
    session._decode = fail(OSError, 'group record unreadable')
    session.trace = lambda eid: (0, {'fields': {}}, [], 0)
    outcome = None
    try:
        outcome = seg.group_and_option(session, [7])
    except seg.Refused as exc:
        assert 'group record unreadable' in str(exc)
    unchanged()
    assert outcome is None, 'unreadable group was treated as absent'


def test_product_and_cli_report_refusal(monkeypatch, source, unchanged, tmp_path, capsys, edit):
    ops = [dict(op='move', eid=7, dx=1, dy=2)]
    before = copy.deepcopy(ops)
    save = NS(_cloud_gate=lambda *a: None, check_dest=lambda *a: None)
    monkeypatch.setattr(sys.modules['rvtballet'], 'save', save, raising=False)
    edit.compose = list
    monkeypatch.setenv('RVTBALLET_SEGEDIT', '1')
    monkeypatch.setattr(seg, 'apply_ops', fail(seg.Refused, 'synthetic edit refused'))
    ss = NS(edits=lambda mid: NS(ops=ops))
    out = str(tmp_path / 'output.synthetic')
    assert seg.product_save(ss, 0, str(source), out) is None
    assert ss.segedit_fallback == {0: 'synthetic edit refused'}
    assert seg.main([str(source), '-o', out, '--move', '7', '1', '2', '0']) == 2
    assert 'REFUSED: synthetic edit refused' in capsys.readouterr().out
    assert ops == before
    unchanged()


@pytest.mark.parametrize('case,message', [
    ('size', 'output size differs'), ('sector', 'outside the rewritten pages'),
    ('ecc', 'page ECC wrong'), ('run', 'member run changed'),
    ('page', 'differs from the source outside the edited members'),
    ('raw', 'does not inflate to the intended bytes'),
    ('untouched', 'untouched member 0 changed'),
    ('tail', 'shifted tail differs'), ('span', 'changed outside the declared edits'),
    ('astr', "reads back None, expected"), ('num', "Double reads back None"),
    ('move', 'origin'),
])
def test_verify_refusals(monkeypatch, session, source, tmp_path, case, message):
    pytest.importorskip('numpy')
    s = session
    raw = sample(64)
    s.sp = part([raw])
    so = part([raw])
    s.J = seg.Joined(s.sp)
    for sp in (s.sp, so):
        sp.ss, sp.chain, sp.plen = 128, [0], 100
        sp.page_len = sp.page_cap = lambda p: 100
        sp.payload = lambda a, n: sample(100)[a:a+n]
        sp.stored = sp.payload
    pages, delta = [], 0
    s._built_mode = 'shift'
    s.dirty_raws = lambda: {}
    if case == 'ecc':
        pages = [0]
    elif case == 'run':
        so.mem = []
    elif case == 'page':
        pages = [0]
        so.payload = lambda a, n: sample(100, 210)[a:a+n]
    elif case == 'untouched':
        so.mem[0] = (44, 83, 64, 47)
    elif case in {'raw', 'tail', 'span'}:
        changed = bytes([raw[0] ^ 1]) + raw[1:]
        s.dirty_raws = lambda: {0: changed}
        if case != 'raw':
            so.member_raw = lambda k: changed
        if case == 'tail':
            delta = 1
            so.payload = lambda a, n: sample(100, 210)[a:a+n]
    elif case in {'astr', 'num', 'move'}:
        args = {'astr': (7, 'old'), 'num': (('Double', 7), 1.25),
                'move': ((1, 2, 3), dict(log=[('Trf.m_or', 0, 24, None)], rec=raw))}
        s.expect = [(7, case, *args[case])]
        monkeypatch.setattr(seg, 'occurrences_in', lambda sp, ks, pats, w: {pats[0]: []})
        log = [(None, 'Trf.m_or', 0, 24, None)] if case == 'move' else []
        monkeypatch.setattr(seg.Session, 'trace', lambda self, eid: (0, {}, log, 24))
        monkeypatch.setitem(sys.modules, 'rvtballet.edit', NS(_eid_val=int, _value_entry=None))
    dest = tmp_path / 'candidate.synthetic'
    data = source.read_bytes()
    if case == 'size':
        data = data[:-1]
    elif case == 'sector':
        data = data[:-1] + bytes([data[-1] ^ 1])
    dest.write_bytes(data)
    before = snapshot(tmp_path)
    monkeypatch.setitem(sys.modules, 'ecc', NS(check=lambda pg: case != 'ecc'))
    monkeypatch.setattr(seg, 'SegPart', lambda *a: so)
    with refused(message):
        seg.verify_output(s, dest, [], delta, pages)
    assert snapshot(tmp_path) == before


@pytest.fixture
def in_place(monkeypatch, writer):
    events = []
    core = NS(Config=NS, gate_open=lambda *a: True, _restore=None)
    guard = NS(Fingerprint=lambda size, stamp, sha: NS(sha256=sha),
               Lock=lambda path: NS(acquire=lambda: events.append('acquired'),
                                    release=lambda: events.append('released')),
               check_unchanged=lambda *a, **kw: None)
    atomic = NS(sweep_own_temps=lambda path: None, _temp_prefix=lambda path: '.save-',
                _step=lambda stage: events.append(stage),
                commit_temp=lambda tmp, path, **kw: os.replace(tmp, path))
    backup = NS(make_backup=lambda *a: 'synthetic backup')
    adapter = NS(source_damage=lambda data: [])
    save = NS(membership=lambda *a: {}, risky_membership=lambda m, ops: m)
    monkeypatch.setattr(sys.modules['rvtballet'], 'save', save, raising=False)
    monkeypatch.setitem(sys.modules, 'savegate.adapters', NS(RvtAdapter=lambda: adapter))
    monkeypatch.setattr(seg, '_savegate', lambda: (core, guard, atomic, backup))
    monkeypatch.setattr(seg, '_validated', lambda ops: ops)
    monkeypatch.setattr(seg, 'file_version', lambda path: '2024')
    monkeypatch.setattr(seg, 'worksharing', lambda path: 'Not enabled')
    monkeypatch.setattr(seg, 'clean_known', lambda sha: True)
    monkeypatch.setattr(seg, 'partition_of', lambda *a: writer.pn)
    monkeypatch.setattr(seg, 'Session', lambda *a, **kw: writer)
    monkeypatch.setattr(seg, 'group_and_option', lambda *a: {})
    writer.move = lambda *a: None
    monkeypatch.setenv('RVTBALLET_ALLOW_OVERWRITE', '1')
    for name in ('RVTBALLET_ALLOW_GROUP_EDIT', 'SEGEDIT_FULL_SOURCE_CHECK',
                 'SEGEDIT_DEPENDENTS_MAX_MB'):
        monkeypatch.delenv(name, raising=False)
    return NS(core=core, events=events, adapter=adapter, save=save, atomic=atomic)


@pytest.mark.parametrize('case,error,message', [
    ('disabled', seg.Refused, 'overwrite is disabled'),
    ('gate', seg.Refused, 'the gate is closed'),
    ('workshared', seg.Refused, 'workshared or of unknown worksharing state'),
    ('limit', seg.Refused, 'file is above 0 MB'),
    ('dependent-io', seg.Refused, 'dependents check failed (read denied)'),
    ('dependent', seg.Refused, 'has dependents'),
    ('stale', seg.Refused, 'content hash differs'),
    ('changed', seg.Refused, 'changed while it was being checked'),
    ('damage', seg.Refused, 'file is damaged (1 problem(s), first: corrupt source)'),
    ('group', seg.Refused, 'part of a group or design option (group 8)'),
    ('verify-refused', seg.Refused, 'output refused'),
    ('verify-io', seg.Refused, 'verify could not read the output (OSError: output unreadable)'),
    ('interrupt', KeyboardInterrupt, 'interrupted after write'),
    ('remove', KeyboardInterrupt, 'interrupted after write'),
    ('restore', seg.Refused, 'previous version was restored'),
    ('restore-failed', seg.Refused, 'RESTORE FAILED (restore denied)'),
])
def test_in_place_refusals(monkeypatch, in_place, source, unchanged, case, error, message):
    env = in_place
    sha = None
    if case == 'disabled':
        monkeypatch.delenv('RVTBALLET_ALLOW_OVERWRITE')
    elif case == 'gate':
        env.core.gate_open = lambda *a: False
    elif case == 'workshared':
        monkeypatch.setattr(seg, 'worksharing', lambda path: None)
    elif case == 'limit':
        monkeypatch.setenv('SEGEDIT_DEPENDENTS_MAX_MB', '0')
    elif case == 'dependent-io':
        env.save.membership = fail(PermissionError, 'read denied')
    elif case == 'dependent':
        env.save.membership = lambda *a: {7: ['joined to 8']}
    elif case == 'stale':
        sha = 'stale synthetic fingerprint'
    elif case in {'changed', 'damage'}:
        monkeypatch.setattr(seg, 'clean_known', lambda sha: False)
        if case == 'changed':
            monkeypatch.setattr(seg, '_sha256_file', lambda path: 'mismatched digest')
        else:
            env.adapter.source_damage = lambda data: ['corrupt source']
    elif case == 'group':
        monkeypatch.setattr(seg, 'group_and_option', lambda *a: {7: ['group 8']})
    elif case == 'verify-refused':
        monkeypatch.setattr(seg, 'verify_output', fail(seg.Refused, 'output refused'))
    elif case == 'verify-io':
        monkeypatch.setattr(seg, 'verify_output', fail(OSError, 'output unreadable'))
    elif case in {'interrupt', 'remove'}:
        env.atomic._step = fail(error, message)
        if case == 'remove':
            remove = os.remove

            def vanished(path):
                remove(path)
                raise FileNotFoundError('temp already gone')

            monkeypatch.setattr(os, 'remove', vanished)
    elif case.startswith('restore'):
        original = source.read_bytes()
        if case == 'restore':
            def restore(path, unused):
                source.write_bytes(original)
            env.core._restore = restore
        else:
            env.core._restore = fail(PermissionError, 'restore denied')

        def wrong_commit(tmp, path, **kw):
            # Simulate a commit that kept the old input and removed the temp.
            os.unlink(tmp)
            if case == 'restore':
                source.write_bytes(sample(512, 210))

        env.atomic.commit_temp = wrong_commit

    ops = [dict(op='move', eid=7, dx=1, dy=2)]
    before = copy.deepcopy(ops)
    with pytest.raises(error, match=re.escape(message)):
        seg.save_in_place(source, ops, expect_sha=sha)
    assert ops == before
    if env.events:
        assert env.events[0] == 'acquired'
        assert env.events[-1] == 'released'
    unchanged()


def test_write_same_missing_path_refused(writer, tmp_path, unchanged):
    path = str(tmp_path / 'missing.synthetic')
    writer.ctx.path = path
    with refused('destination is the source'):
        writer.write(path)
    unchanged()


@pytest.mark.xfail(strict=True, raises=IndexError,
                   reason='Fit can produce an empty patch list that the page writer indexes')
def test_empty_patches_produce_no_pages(monkeypatch, session, unchanged):
    monkeypatch.setitem(sys.modules, 'ecc', NS())
    unchanged()
    assert list(session.new_stream_pages([], 0)) == []
    unchanged()


@pytest.mark.xfail(strict=True, reason='Direct clone leaves an incomplete destination after a short copy')
def test_clone_failure_does_not_leave_partial_destination(monkeypatch, source, tmp_path, unchanged):
    import fcntl
    import shutil

    monkeypatch.setattr(fcntl, 'ioctl', fail(OSError, 'no reflink'))
    monkeypatch.setattr(os, 'copy_file_range', fail(OSError, 'range copy unavailable'))
    monkeypatch.setattr(shutil, 'copyfileobj', lambda fi, fo, n: fo.write(fi.read(1)))
    with pytest.raises(OSError, match='short copy'):
        seg.clone_file(source, tmp_path / 'copy.synthetic')
    unchanged()


@pytest.mark.xfail(strict=True, reason='Short pwrite is counted as a full sector write')
def test_short_sector_write_refused(monkeypatch, writer, tmp_path, unchanged):
    dest = tmp_path / 'copy.synthetic'
    pwrite = os.pwrite

    def short_write(fd, data, offset):
        return pwrite(fd, data[:1], offset)

    monkeypatch.setattr(os, 'pwrite', short_write)
    try:
        writer.write(str(dest), verify=False, fsync=False)
    except OSError as exc:
        assert 'short' in str(exc).lower()
    unchanged()


@pytest.mark.xfail(strict=True, reason='In-place save suppresses persistent temporary-file cleanup errors')
def test_cleanup_permission_failure_leaves_temp(monkeypatch, in_place, source, unchanged):
    in_place.atomic._step = fail(KeyboardInterrupt, 'interrupted after write')
    monkeypatch.setattr(os, 'remove', fail(PermissionError, 'cannot remove temporary file'))
    ops = [dict(op='move', eid=7, dx=1, dy=2)]
    before = copy.deepcopy(ops)
    with pytest.raises(KeyboardInterrupt, match='interrupted after write'):
        seg.save_in_place(source, ops)
    assert ops == before
    unchanged()
