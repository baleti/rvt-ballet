"""c6x-rvtread 2026-11-11: the RVT source_damage gate must flag single-bit damage in small metadata streams that neither page ECC nor a checksum covers
(whole-stream flip trial with source_damage as judge on the 2024 template: RevitPreview4.0 40/40 flips missed before). Autodesk sample from the local corpus."""
import os, sys, pytest
sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
from savegate import adapters
import cfb
F = os.path.expanduser('~/rvt-research/corpus/2024/71_Construction-DefaultMetric.rte')
pytestmark = pytest.mark.skipif(not os.path.exists(F), reason='no corpus sample')

def _flip(tmp_path, stream, off, bit):
    b = open(F, 'rb').read(); c = cfb.CFB(b); st = c.streams()[stream]; x = bytearray(st.data); x[off] ^= 1 << bit; st.data = bytes(x)
    p = str(tmp_path / 'x.rte'); cfb.write(c, p); return open(p, 'rb').read()

def test_clean_sample_not_flagged():
    assert adapters.RvtAdapter().source_damage(open(F, 'rb').read()) == []

@pytest.mark.parametrize('rel,bit', [(12, 0), (30, 5), (200, 3), ('iend', 1)])
def test_preview_png_flip_detected(tmp_path, rel, bit):
    d = cfb.CFB(open(F, 'rb').read()).streams()['RevitPreview4.0'].data; i = d.find(b'\x89PNG')
    off = d.find(b'IEND') + 5 if rel == 'iend' else i + rel      # a CRC byte of the closing IEND chunk
    errs = adapters.RvtAdapter().source_damage(_flip(tmp_path, 'RevitPreview4.0', off, bit))
    assert any('RevitPreview4.0' in e for e in errs), errs

def _bfi_off(key):
    d = cfb.CFB(open(F, 'rb').read()).streams()['BasicFileInfo'].data
    k = key.encode('utf-16le'); i = d.find(k)
    if i < 0: i = d.find(b'\x00' + k) + 1 if d.find(b'\x00' + k) >= 0 else -1
    assert i >= 0
    return i + len(k)      # first value character (low byte of the UTF-16 unit)

@pytest.mark.parametrize('key,bit', [('Unique Document Increments: ', 0), ('Unique Document Increments: ', 1), ('Unique Document GUID: ', 0), ('Unique Document GUID: ', 2)])
def test_basicfileinfo_cross_check_detected(tmp_path, key, bit):
    errs = adapters.RvtAdapter().source_damage(_flip(tmp_path, 'BasicFileInfo', _bfi_off(key), bit))
    assert any('BasicFileInfo' in e for e in errs), errs

@pytest.mark.parametrize('old,new', [(b'Keynote Table', b'Keynote Tablf'), (b'Relative to Library', b'Relative to Librarx'), (b'<DesiredLoadState>Loaded', b'<DesiredLoadState>Loadee'), (b'version="5"', b'version="4"'), (b'<LastSavedPath>', b'<LastSavedPatg>')])
def test_transmissiondata_schema_flip_detected(tmp_path, old, new):
    d = cfb.CFB(open(F, 'rb').read()).streams()['TransmissionData'].data; u = old.decode().encode('utf-16le'); i = d.find(u)
    assert i >= 0, old
    b = open(F, 'rb').read(); c = cfb.CFB(b); st = c.streams()['TransmissionData']; x = bytearray(st.data)
    x[i:i + len(u)] = new.decode().encode('utf-16le'); st.data = bytes(x); p = str(tmp_path / 'x.rte'); cfb.write(c, p)
    errs = adapters.RvtAdapter().source_damage(open(p, 'rb').read())
    assert any('TransmissionData' in e for e in errs), errs

@pytest.mark.parametrize('where,bit', [('sig', 0), ('cd', 2), ('cd_name', 1), ('data', 4)])
def test_projectinformation_zip_flip_detected(tmp_path, where, bit):
    d = cfb.CFB(open(F, 'rb').read()).streams()['ProjectInformation'].data
    off = {'sig': 0, 'cd': d.rfind(b'PK\x01\x02') + 16, 'cd_name': d.rfind(b'PK\x01\x02') + 46, 'data': 60}[where]
    errs = adapters.RvtAdapter().source_damage(_flip(tmp_path, 'ProjectInformation', off, bit))
    assert any('ProjectInformation' in e for e in errs), (where, errs)

@pytest.mark.parametrize('where,rel,bit', [('block', 3, 2), ('block', 12, 5), ('gzhdr', 4, 1), ('gzhdr', 9, 0)])
def test_contents_constant_blocks_flip_detected(tmp_path, where, rel, bit):
    d = cfb.CFB(open(F, 'rb').read()).streams()['Contents'].data
    n12 = int.from_bytes(d[12:16], 'little'); j = 82 + n12
    off = 16 + n12 + 48 + rel if where == 'block' else j + 8 + rel
    errs = adapters.RvtAdapter().source_damage(_flip(tmp_path, 'Contents', off, bit))
    assert any('Contents' in e for e in errs), (where, errs)

@pytest.mark.parametrize('key,rel,bit', [('Central Model Path: ', 0, 1), ('Author: ', 2, 0), ('Open Workset Default: ', -3, 2),
                                         ('Central Model Identity: ', 0, 0), ('Format: ', 0, 3), ('Locale when saved: ', 1, 0)])
def test_basicfileinfo_labels_and_values_detected(tmp_path, key, rel, bit):
    """label characters (the vocabulary is closed in 11368 genuine files), the Format year and Model Identity == Central Model Identity"""
    off = _bfi_off(key) - 2 * len(key) + 2 * len(key) + rel * 2 if False else _bfi_off(key) - 2 * len(key) + (rel if rel >= 0 else 2 * len(key) + rel * 2)
    errs = adapters.RvtAdapter().source_damage(_flip(tmp_path, 'BasicFileInfo', off, bit))
    assert any('BasicFileInfo' in e for e in errs), (key, errs)

G26 = os.path.expanduser('~/rvtfix/corpus/2026/75_Precast_Detailing-DefaultMetricCHS.rte')
@pytest.mark.skipif(not os.path.exists(G26), reason='no 2026 sample')
@pytest.mark.parametrize('rel,bit', [(0, 0), (4, 1), (9, 3)])
def test_contents_2026_gzip_header_flip_detected(tmp_path, rel, bit):
    b = open(G26, 'rb').read(); c = cfb.CFB(b); st = c.streams()['Contents']; assert st.data[4] == 28
    x = bytearray(st.data); x[24 + rel] ^= 1 << bit; st.data = bytes(x); p = str(tmp_path / 'x.rte'); cfb.write(c, p)
    a = adapters.RvtAdapter(); errs = [e for e in a._rvt_contents(bytes(x))] if hasattr(a, '_rvt_contents') else adapters._rvt_contents_damage(bytes(x))
    assert any('Contents' in e for e in errs), errs

F17 = os.path.expanduser('~/rvt-research/corpus/2017/00_rst_basic_sample_project.rvt')

@pytest.mark.skipif(not os.path.exists(F17), reason='no 2017 sample')
def test_2017_text_layout_not_flagged():
    """Revit 2017 BasicFileInfo has no Format/Model Identity/Author labels; the 2018+ vocabulary rules flagged this genuine Autodesk sample."""
    assert not adapters.RvtAdapter().source_damage(open(F17, 'rb').read())


def test_duplicate_stream_name_in_directory_detected():
    """two directory entries with one name (TransmissionData renamed to BasicFileInfo): the stream dict collapsed them and the gate saw nothing (0 findings before)."""
    import struct, olefile
    raw = bytearray(open(F, 'rb').read()); o = olefile.OleFileIO(F); ssz = o.sectorsize
    s = struct.unpack_from('<I', raw, 0x30)[0]; chain = []
    while s < 0xFFFFFFFA: chain.append(s); s = o.fat[s]
    ent = lambda i: (chain[i // (ssz // 128)] + 1) * ssz + (i % (ssz // 128)) * 128
    ix = {e.name: i for i, e in enumerate(o.direntries) if e is not None and e.entry_type == 2}
    a, b = ent(ix['BasicFileInfo']), ent(ix['TransmissionData']); raw[b:b + 66] = raw[a:a + 66]
    assert adapters.RvtAdapter().source_damage(bytes(raw))


@pytest.mark.parametrize('name', ['Contents', 'TransmissionData', 'ContentDocuments'])
def test_missing_core_stream_detected(name):
    """directory entry of a core stream marked unallocated: stream vanishes; these three were not in the required list (0 findings)."""
    import struct, olefile
    raw = bytearray(open(F, 'rb').read()); o = olefile.OleFileIO(F); ssz = o.sectorsize
    s = struct.unpack_from('<I', raw, 0x30)[0]; chain = []
    while s < 0xFFFFFFFA: chain.append(s); s = o.fat[s]
    ent = lambda i: (chain[i // (ssz // 128)] + 1) * ssz + (i % (ssz // 128)) * 128
    i = next(i for i, e in enumerate(o.direntries) if e is not None and e.entry_type == 2 and e.name == name)
    raw[ent(i) + 66] = 0
    assert any('missing' in x for x in adapters.RvtAdapter().source_damage(bytes(raw)))


@pytest.mark.parametrize('off,bit', [(8, 1), (24, 2), (26, 0), (28, 1), (36, 3), (52, 0), (56, 2), (68, 0), (72, 0)])
def test_container_header_constant_field_flip_detected(off, bit):
    raw = bytearray(open(F, 'rb').read()); raw[off] ^= 1 << bit
    assert any('container header' in x or 'unreadable' in x for x in adapters.RvtAdapter().source_damage(bytes(raw)))


@pytest.mark.parametrize('off,bit', [(44, 0), (44, 1), (40, 0), (40, 3), (64, 0), (64, 2)])
def test_container_header_count_flip_detected(off, bit):
    """number of FAT / directory / mini-FAT sectors in the header must equal what the FAT/DIFAT say (24 of 24 such flips passed before)."""
    raw = bytearray(open(F, 'rb').read()); raw[off] ^= 1 << bit
    assert any('container header' in x or 'unreadable' in x for x in adapters.RvtAdapter().source_damage(bytes(raw)))


def test_restamped_deflate_corruption_in_partition_member_detected():
    """one flipped bit inside a partition member's deflate data with the page ECC re-stamped: the member walker silently DROPPED that member (403 of 404 members), every remaining member was self-consistent and the gate reported nothing (7 of 40 such flips escaped)."""
    import sys as _s, zlib, tempfile
    _s.path.insert(0, os.path.expanduser('~/rvt-research/write-lab')); _s.path.insert(0, os.path.expanduser('~/rvt-research'))
    import cfb as _cfb, rvtw, wlpart
    raw = open(F, 'rb').read(); name = 'Partitions/59'
    c = _cfb.CFB(raw); st = c.streams()[name]; s = rvtw.Stream(st.data); mem = wlpart.Partition(s).mem
    m = mem[322]; P = bytearray(s.payload); P[m['pos'] + 1537] ^= 2
    try: zlib.decompressobj(-15).decompress(bytes(P)[m['pos'] + 10:m['end'] - 8]); pytest.skip('this member layout differs: flip is harmless')
    except zlib.error: pass
    st.data = s.build(bytes(P)); out = tempfile.mkdtemp() + '/m.bin'; _cfb.write(c, out)
    assert adapters.RvtAdapter().source_damage(open(out, 'rb').read())


def test_elemtable_row_count_lowered_detected():
    """ElemTable row count lowered by one with gzip CRC and page ECC re-stamped: Revit 2024 refuses such a file (CorruptModelException) and the gate was silent (24 of 24 self-consistent ElemTable edits passed)."""
    import sys as _s, zlib, struct, tempfile
    _s.path.insert(0, os.path.expanduser('~/rvt-research/write-lab')); _s.path.insert(0, os.path.expanduser('~/rvt-research'))
    import cfb as _cfb, rvtw
    raw = open(F, 'rb').read(); c = _cfb.CFB(raw); st = c.streams()['Global/ElemTable']; s = rvtw.Stream(st.data); P = s.payload; i = P.find(rvtw.GZ)
    body = bytearray(zlib.decompressobj(-15).decompress(P[i + 10:])); n = struct.unpack_from('<I', body, 2)[0]; struct.pack_into('<I', body, 2, n - 1)
    st.data = s.build(P[:i] + rvtw.gz_member(bytes(body), P[i:i + 10])); out = tempfile.mkdtemp() + '/m.bin'; _cfb.write(c, out)
    assert any('ElemTable' in x for x in adapters.RvtAdapter().source_damage(open(out, 'rb').read()))
    assert not any('ElemTable' in x for x in adapters.RvtAdapter().source_damage(raw))      # the genuine file stays clean


def test_elemtable_row_count_raised_detected():
    """ElemTable row count RAISED by one with gzip CRC and page ECC re-stamped: Revit 2024 refuses it (CorruptModelException), the gate was silent."""
    import sys as _s, zlib, struct, tempfile
    _s.path.insert(0, os.path.expanduser('~/rvt-research/write-lab')); _s.path.insert(0, os.path.expanduser('~/rvt-research'))
    import cfb as _cfb, rvtw
    raw = open(F, 'rb').read(); c = _cfb.CFB(raw); st = c.streams()['Global/ElemTable']; s = rvtw.Stream(st.data); P = s.payload; i = P.find(rvtw.GZ)
    body = bytearray(zlib.decompressobj(-15).decompress(P[i + 10:])); n = struct.unpack_from('<I', body, 2)[0]; struct.pack_into('<I', body, 2, n + 1)
    st.data = s.build(P[:i] + rvtw.gz_member(bytes(body), P[i:i + 10])); out = tempfile.mkdtemp() + '/m.bin'; _cfb.write(c, out)
    assert any('ElemTable' in x for x in adapters.RvtAdapter().source_damage(open(out, 'rb').read()))


def test_history_cut_short_detected():
    """Global/History cut short by 8 bytes (gzip CRC and page ECC re-stamped): Revit 2024 refuses it (InternalException); the gate was silent. Genuine History streams end with a zero u32."""
    import sys as _s, zlib, tempfile
    _s.path.insert(0, os.path.expanduser('~/rvt-research/write-lab')); _s.path.insert(0, os.path.expanduser('~/rvt-research'))
    import cfb as _cfb, rvtw
    raw = open(F, 'rb').read(); c = _cfb.CFB(raw); st = c.streams()['Global/History']; s = rvtw.Stream(st.data); P = s.payload; i = P.find(rvtw.GZ)
    body = zlib.decompressobj(-15).decompress(P[i + 10:])
    st.data = s.build(P[:i] + rvtw.gz_member(body[:-8], P[i:i + 10])); out = tempfile.mkdtemp() + '/m.bin'; _cfb.write(c, out)
    assert any('History' in x for x in adapters.RvtAdapter().source_damage(open(out, 'rb').read()))


@pytest.mark.parametrize('CUT', [5, 8])
def test_partitiontable_cut_short_detected(CUT):
    """Global/PartitionTable cut short by 5 bytes (5 bytes: end marker) and by 8 bytes (length formula 71 + 2 * name length) (gzip CRC and page ECC re-stamped): Revit 2024 refuses it (CorruptModelException); the gate was silent. Genuine tables end with 01 00 00 00 00 00 00 00."""
    import sys as _s, zlib, tempfile
    _s.path.insert(0, os.path.expanduser('~/rvt-research/write-lab')); _s.path.insert(0, os.path.expanduser('~/rvt-research'))
    import cfb as _cfb, rvtw
    raw = open(F, 'rb').read(); c = _cfb.CFB(raw); st = c.streams()['Global/PartitionTable']; s = rvtw.Stream(st.data); P = s.payload; i = P.find(rvtw.GZ)
    body = zlib.decompressobj(-15).decompress(P[i + 10:])
    st.data = s.build(P[:i] + rvtw.gz_member(body[:-CUT], P[i:i + 10])); out = tempfile.mkdtemp() + '/m.bin'; _cfb.write(c, out)
    assert any('PartitionTable' in x for x in adapters.RvtAdapter().source_damage(open(out, 'rb').read()))


@pytest.mark.parametrize('name', ['Global/DocumentIncrementTable', 'Global/ContentDocuments'])
def test_other_global_streams_cut_short_detected(name):
    """DocumentIncrementTable / ContentDocuments cut short by 8 bytes (gzip CRC and page ECC re-stamped): Revit 2024 refuses the DocumentIncrementTable case (CorruptModelException); the gate was silent for both."""
    import sys as _s, zlib, tempfile
    _s.path.insert(0, os.path.expanduser('~/rvt-research/write-lab')); _s.path.insert(0, os.path.expanduser('~/rvt-research'))
    import cfb as _cfb, rvtw
    raw = open(F, 'rb').read(); c = _cfb.CFB(raw); st = c.streams()[name]; s = rvtw.Stream(st.data); P = s.payload; i = P.find(rvtw.GZ)
    body = zlib.decompressobj(-15).decompress(P[i + 10:])
    st.data = s.build(P[:i] + rvtw.gz_member(body[:-8], P[i:i + 10])); out = tempfile.mkdtemp() + '/m.bin'; _cfb.write(c, out)
    assert any(name in x for x in adapters.RvtAdapter().source_damage(open(out, 'rb').read()))


@pytest.mark.parametrize('off', [1, 22, 36, 43])
def test_partition_header_constant_byte_flip_detected(off):
    """a bit flipped at a constant byte of the 44-byte partition header (page ECC re-stamped): offset 1 is refused by Revit 2024 (CorruptModelException); the gate was silent for all 44 offsets."""
    import sys as _s, tempfile
    _s.path.insert(0, os.path.expanduser('~/rvt-research/write-lab')); _s.path.insert(0, os.path.expanduser('~/rvt-research'))
    import cfb as _cfb, rvtw
    raw = open(F, 'rb').read(); c = _cfb.CFB(raw); name = next(n for n in c.streams() if n.startswith('Partitions/')); st = c.streams()[name]; s = rvtw.Stream(st.data); P = bytearray(s.payload); P[off] ^= 0x01
    st.data = s.build(bytes(P)); out = tempfile.mkdtemp() + '/m.bin'; _cfb.write(c, out)
    assert any('partition header' in x for x in adapters.RvtAdapter().source_damage(open(out, 'rb').read()))


def test_partition_name_must_occur_in_document_increment_table():
    """a partition stream renamed to a number the DocumentIncrementTable does not mention (directory name-length flip: checksum-clean) must be flagged; the genuine names pass."""
    import sys as _s
    _s.path.insert(0, os.path.expanduser('~/rvt-research/write-lab')); _s.path.insert(0, os.path.expanduser('~/rvt-research'))
    import cfb as _cfb
    from savegate.adapters import _rvt_partition_names_damage
    S = dict(_cfb.CFB(open(F, 'rb').read()).streams())
    assert _rvt_partition_names_damage(S) == []
    k = next(n for n in S if n.startswith('Partitions/'))
    S2 = {(n if n != k else 'Partitions/9999'): v for n, v in S.items()}
    assert _rvt_partition_names_damage(S2)


def test_partition_header_word8_must_match_contentdocuments():
    """a bit flipped at offset 8 of a partition payload header (page ECC re-stamped) is refused by Revit 2024; the gate was silent (offset 8 is variable: 10 genuine values). The word equals the first word of Global/ContentDocuments in 11445 of 11446 real+corpus files."""
    import sys as _s, tempfile
    _s.path.insert(0, os.path.expanduser('~/rvt-research/write-lab')); _s.path.insert(0, os.path.expanduser('~/rvt-research'))
    import cfb as _cfb, rvtw
    raw = open(F, 'rb').read(); c = _cfb.CFB(raw); name = next(n for n in c.streams() if n.startswith('Partitions/')); st = c.streams()[name]; s = rvtw.Stream(st.data); P = bytearray(s.payload); P[8] ^= 0x01
    st.data = s.build(bytes(P)); out = tempfile.mkdtemp() + '/m.bin'; _cfb.write(c, out)
    assert any('ContentDocuments' in x for x in adapters.RvtAdapter().source_damage(open(out, 'rb').read()))


def test_contentdocuments_word6_follows_word0():
    """the word at offset 6 of the inflated ContentDocuments is the first word minus one in 4054 of 4054 non-trivial streams; a flip at offset 6 (gzip/ECC re-stamped) must be flagged."""
    import sys as _s, zlib, tempfile
    _s.path.insert(0, os.path.expanduser('~/rvt-research/write-lab')); _s.path.insert(0, os.path.expanduser('~/rvt-research'))
    import cfb as _cfb, rvtw
    raw = open(F, 'rb').read(); c = _cfb.CFB(raw); st = c.streams()['Global/ContentDocuments']; s = rvtw.Stream(st.data); P = s.payload; i = P.find(rvtw.GZ)
    body = bytearray(zlib.decompressobj(-15).decompress(P[i + 10:])); body[6] ^= 0x01
    st.data = s.build(P[:i] + rvtw.gz_member(bytes(body), P[i:i + 10])); out = tempfile.mkdtemp() + '/m.bin'; _cfb.write(c, out)
    assert any('ContentDocuments' in x for x in adapters.RvtAdapter().source_damage(open(out, 'rb').read()))
