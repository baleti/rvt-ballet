"""c7x-fam2020 2026-11-13: partition record stamp = Adler-32 of the record body. One flipped stamp bit, member re-deflated to the same compressed length, gzip CRC and page ECC re-stamped, passed every gate check before (test fails without _record_stamp_bad). Autodesk sample family."""
import os, sys, struct, zlib, tempfile, pytest
sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
from savegate import adapters
F = os.path.expanduser('~/rvt-samples/racbasicsamplefamily-2025.rfa')
pytestmark = pytest.mark.skipif(not os.path.exists(F), reason='no Autodesk sample')


def _flip_first_stamp(field='stamp'):
    import cfb, rvtw
    raw = open(F, 'rb').read(); c = cfb.CFB(raw); ss = c.streams(); pn = sorted(k for k in ss if k.startswith('Partitions/'))[0]; st = ss[pn]; s = rvtw.Stream(st.data); P = s.payload
    p = P.find(rvtw.GZ)
    while p >= 0:
        d = zlib.decompressobj(-15); body = bytearray(d.decompress(P[p + 10:])); end = len(P) - len(d.unused_data) + 8
        for o in range(8 if field == 'gap' else 0, len(body) - 20):
            s_, L = struct.unpack_from('<II', body, o + 8)
            if 0 < L < 3000 and o + 16 + L <= len(body) and zlib.adler32(bytes(body[o + 16:o + 16 + L])) == s_:
                body[o + {'stamp': 8, 'len': 12, 'gap': -4}[field]] ^= 1      # stamp / record length / the 4-byte previous-length field before the record
                m = rvtw.gz_member(bytes(body), P[p:p + 10], target_deflate_len=end - p - 18)
                if len(m) != end - p: break
                st.data = s.build(P[:p] + m + P[end:]); f = tempfile.mkdtemp() + '/m.rfa'; cfb.write(c, f)
                return open(f, 'rb').read()
        p = P.find(rvtw.GZ, end)
    pytest.skip('no member could be re-deflated to the same length')


def test_genuine_sample_clean():
    assert adapters.RvtAdapter().source_damage(open(F, 'rb').read()) == []


def test_flipped_record_stamp_detected():
    out = _flip_first_stamp()
    assert any('Adler-32' in x for x in adapters.RvtAdapter().source_damage(out))


def test_flipped_record_length_detected():
    """one record-length bit (member re-deflated to the same size, gzip CRC + ECC re-stamped) misaligns the record walk: passed every check before (2024-2026 layout only)."""
    out = _flip_first_stamp('len')
    assert any('record walk fails' in x or 'Adler-32' in x for x in adapters.RvtAdapter().source_damage(out))


def test_flipped_previous_length_field_detected():
    """the 4-byte field before each record = body length of the previous record (154 of 154 genuine partition streams); one flipped bit there with CRC + ECC re-stamped passed every check before."""
    out = _flip_first_stamp('gap')
    assert any('previous record body length' in x or 'record walk fails' in x for x in adapters.RvtAdapter().source_damage(out))


def test_elemtable_row_id_flip_detected():
    """c7x-fam2020 2026-11-14: a 2024+ ElemTable row (40 bytes, bytes 8..11 zero) repeats its id at offset 20 (0 exceptions in 382059 rows of 55 genuine files); one id bit flipped with gzip CRC + ECC re-stamped passed every check."""
    import cfb, rvtw
    G = os.path.expanduser('~/rvt-research/corpus/2024/71_Construction-DefaultMetric.rte')
    if not os.path.exists(G): pytest.skip('no 2024 Autodesk template')
    raw = open(G, 'rb').read(); assert adapters.RvtAdapter().source_damage(raw) == []
    c = cfb.CFB(raw); st = c.streams()['Global/ElemTable']; s = rvtw.Stream(st.data); P = s.payload; i = P.find(rvtw.GZ)
    body = bytearray(zlib.decompressobj(-15).decompress(P[i + 10:])); n = struct.unpack_from('<I', body, 2)[0]
    if len(body) - 6 - 40 * n not in range(0, 64): pytest.skip('not the 40-byte layout')
    q = next(q for q in range(n) if not any(body[6 + 40 * q + 8:6 + 40 * q + 12]))
    body[6 + 40 * q] ^= 1
    st.data = s.build(P[:i] + rvtw.gz_member(bytes(body), P[i:i + 10])); f = tempfile.mkdtemp() + '/m.rte'; cfb.write(c, f)
    assert any('repeat its element id' in x for x in adapters.RvtAdapter().source_damage(open(f, 'rb').read()))


def test_elemtable_28byte_row_id_flip_detected():
    """2018-2023 ElemTable rows are 28 bytes and repeat the id (u32) at offset 4 (190500 rows of 82 genuine files, 0 exceptions); one id bit flipped with gzip CRC + ECC re-stamped passed every check."""
    import cfb, rvtw
    G = os.path.expanduser('~/rvt-research/corpus/2020/18_rst_basic_sample_project.rvt')
    if not os.path.exists(G): pytest.skip('no 2020 Autodesk sample')
    raw = open(G, 'rb').read(); assert adapters.RvtAdapter().source_damage(raw) == []
    c = cfb.CFB(raw); st = c.streams()['Global/ElemTable']; s = rvtw.Stream(st.data); P = s.payload; i = P.find(rvtw.GZ)
    body = bytearray(zlib.decompressobj(-15).decompress(P[i + 10:])); n = struct.unpack_from('<I', body, 2)[0]
    if len(body) - 6 - 28 * n not in (19, 451): pytest.skip('not the 28-byte layout')
    body[6 + 28 * 5] ^= 1
    st.data = s.build(P[:i] + rvtw.gz_member(bytes(body), P[i:i + 10])); f = tempfile.mkdtemp() + '/m.rvt'; cfb.write(c, f)
    assert any('repeat its element id' in x for x in adapters.RvtAdapter().source_damage(open(f, 'rb').read()))


def test_partition_header_record_count_flip_detected():
    """the u32 at partition payload offset 14 = number of records in the first document minus one (146 of 146 genuine parseable partition streams, both id widths); one flipped bit there (page ECC re-stamped, no other change) passed every check before."""
    import cfb, rvtw
    raw = open(F, 'rb').read(); assert adapters.RvtAdapter().source_damage(raw) == []
    c = cfb.CFB(raw); ss = c.streams(); pn = sorted(k for k in ss if k.startswith('Partitions/'))[0]; s = rvtw.Stream(ss[pn].data); P = bytearray(s.payload); P[14] ^= 1
    ss[pn].data = s.build(bytes(P)); f = tempfile.mkdtemp() + '/m.rfa'; cfb.write(c, f)
    assert any('record count in the partition header' in x for x in adapters.RvtAdapter().source_damage(open(f, 'rb').read()))


def test_partition_header_word18_must_match_other_partitions():
    """header word at offset 18 is equal in every partition of a genuine multi-partition file; one flipped bit in the second partition (page ECC re-stamped) passed every check before."""
    import cfb, rvtw
    G = os.path.expanduser('~/rvt-research/corpus/2019/12_rst_basic_sample_project.rvt')
    if not os.path.exists(G): pytest.skip('no 2019 Autodesk sample project')
    raw = open(G, 'rb').read(); ss = cfb.CFB(raw).streams(); pns = sorted(k for k in ss if k.startswith('Partitions/'))
    if len(pns) < 2: pytest.skip('single partition')
    assert adapters.RvtAdapter().source_damage(raw) == []
    c = cfb.CFB(raw); ss = c.streams(); s = rvtw.Stream(ss[pns[1]].data); P = bytearray(s.payload); P[18] ^= 1
    ss[pns[1]].data = s.build(bytes(P)); f = tempfile.mkdtemp() + '/m.rvt'; cfb.write(c, f)
    assert any('offset 18' in x for x in adapters.RvtAdapter().source_damage(open(f, 'rb').read()))
