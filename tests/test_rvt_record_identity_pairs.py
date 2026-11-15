"""RvtAdapter._record_identity on real Revit-validated edit pairs (Autodesk 2024 sample projects, local only, skipped when absent):
the declared elements may change, nothing else may (c7x-fam2020 11-14)."""
import os, pytest
from savegate.adapters import RvtAdapter
H = os.path.expanduser('~')
ADD = (H + '/c3x-tmp/rvtadd/aw/src.rvt', H + '/c3x-tmp/rvtadd/aw2/valid.rvt')           # wall 1028040 added (Revit 2024 VM PASS)
DEL = (H + '/rb-tmp/res24_base.rvt', H + '/rb-tmp/c5x_door24del2.rvt')                # door 147505 + tag 233172 deleted
MOD = (H + '/rb-tmp/res24_base.rvt', H + '/rb-tmp/c3x_mark2.rvt')                     # Mark of 159330 and 159377 changed

def _chk(pair, manifest):
    return RvtAdapter()._record_identity([open(pair[0], 'rb').read(), open(pair[1], 'rb').read()], manifest)

@pytest.mark.skipif(not all(os.path.exists(p) for p in ADD), reason='local pair absent')
def test_add_declared_ok_and_undeclared_refused():
    assert _chk(ADD, {'added': ['el:1028040']}) == []
    assert _chk(ADD, {'modified': ['el:1']})          # new records with no add declared

@pytest.mark.skipif(not all(os.path.exists(p) for p in DEL), reason='local pair absent')
def test_delete_declared_ok_and_under_declared_refused():
    assert _chk(DEL, {'deleted': ['el:147505', 'el:233172']}) == []
    assert _chk(DEL, {'deleted': ['el:147505']})

@pytest.mark.skipif(not all(os.path.exists(p) for p in MOD), reason='local pair absent')
def test_modify_declared_ok_and_other_element_refused():
    assert _chk(MOD, {'modified': ['el:159330', 'el:159377']}) == []
    assert _chk(MOD, {'modified': ['el:159330']})

@pytest.mark.skipif(not all(os.path.exists(p) for p in MOD), reason='local pair absent')
def test_modify_only_global_latest_zero_append_refused(tmp_path):
    """c7x-fam2020 11-14: Global/Latest +16 zero bytes (Revit 2021/2024 refuse it, ECC cannot see it) must be refused for a modify-only edit; the genuine pair stays clean."""
    import sys; sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab')); import cfb
    src, out = open(MOD[0], 'rb').read(), open(MOD[1], 'rb').read()
    m = {'modified': ['el:159330', 'el:159377']}
    def chk(o):
        a = RvtAdapter(); a._verify_bufs = [src, o]; return [x for x in a.extra_checks(m) if x[0] == 'latest_bytes']
    assert chk(out) == []
    c = cfb.CFB(out); st = c.streams()['Global/Latest']; st.data = bytes(st.data) + bytes(16)
    cfb.write(c, str(tmp_path / 'm.bin')); bad = open(tmp_path / 'm.bin', 'rb').read()
    assert bad != out and chk(bad)

@pytest.mark.skipif(not all(os.path.exists(p) for p in DEL + ADD), reason='local pair absent')
@pytest.mark.parametrize('pair,m', [(DEL, {'deleted': ['el:147505', 'el:233172']}), (ADD, {'added': ['el:1028040']})])
def test_add_delete_global_latest_resize_refused(tmp_path, pair, m):
    import sys; sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab')); import cfb
    src, out = open(pair[0], 'rb').read(), open(pair[1], 'rb').read()
    def chk(o):
        a = RvtAdapter(); a._verify_bufs = [src, o]; return [x for x in a.extra_checks(m) if x[0] == 'latest_size']
    assert chk(out) == []
    c = cfb.CFB(out); st = c.streams()['Global/Latest']; st.data = bytes(st.data) + bytes(16)
    cfb.write(c, str(tmp_path / 'm.bin')); assert chk(open(tmp_path / 'm.bin', 'rb').read())

@pytest.mark.skipif(not all(os.path.exists(p) for p in MOD), reason='local pair absent')
@pytest.mark.parametrize('stream', ['Formats/Latest', 'Global/ElemTable', 'BasicFileInfo', 'Contents', 'Global/History'])
def test_modify_only_other_stream_tail_append_refused(tmp_path, stream):
    import sys; sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab')); import cfb
    src, out = open(MOD[0], 'rb').read(), open(MOD[1], 'rb').read(); m = {'modified': ['el:159330', 'el:159377']}
    def chk(o):
        a = RvtAdapter(); a._verify_bufs = [src, o]; return [x for x in a.extra_checks(m) if x[0] == 'stream_bytes']
    assert chk(out) == []
    c = cfb.CFB(out); st = c.streams()[stream]; st.data = bytes(st.data) + bytes(16)
    cfb.write(c, str(tmp_path / 'm.bin')); assert chk(open(tmp_path / 'm.bin', 'rb').read())

@pytest.mark.skipif(not all(os.path.exists(p) for p in DEL + ADD), reason='local pair absent')
@pytest.mark.parametrize('pair,m', [(DEL, {'deleted': ['el:147505', 'el:233172']}), (ADD, {'added': ['el:1028040']})])
@pytest.mark.parametrize('stream', ['Formats/Latest', 'BasicFileInfo', 'Contents', 'Global/History'])
def test_add_delete_other_stream_tail_append_refused(tmp_path, pair, m, stream):
    import sys; sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab')); import cfb
    src, out = open(pair[0], 'rb').read(), open(pair[1], 'rb').read()
    def chk(o):
        a = RvtAdapter(); a._verify_bufs = [src, o]; return [x for x in a.extra_checks(m) if x[0] == 'stream_bytes']
    assert chk(out) == []
    c = cfb.CFB(out); st = c.streams()[stream]; st.data = bytes(st.data) + bytes(16)
    cfb.write(c, str(tmp_path / 'm.bin')); assert chk(open(tmp_path / 'm.bin', 'rb').read())

@pytest.mark.skipif(not all(os.path.exists(p) for p in MOD), reason='local pair absent')
def test_modify_partition_zero_append_refused(tmp_path):
    """c7x-fam2020 item 322: zero bytes appended to a changed partition payload were accepted (record_identity and all stream checks blind to the tail)."""
    import sys; sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab')); import cfb, rvtw
    src, out = open(MOD[0], 'rb').read(), open(MOD[1], 'rb').read(); m = {'modified': ['el:159330', 'el:159377']}
    def chk(o):
        a = RvtAdapter(); a._verify_bufs = [src, o]; return [x for x in a.extra_checks(m) if x[0] == 'partition_size']
    assert chk(out) == []
    c = cfb.CFB(out); S = c.streams(); k = 'Partitions/13'
    st = rvtw.Stream(S[k].data); st.payload = bytes(st.payload) + bytes(16); S[k].data = st.build(st.payload)
    cfb.write(c, str(tmp_path / 'm.bin')); assert chk(open(tmp_path / 'm.bin', 'rb').read())


@pytest.mark.skipif(not all(os.path.exists(p) for p in MOD), reason='local pair absent')
def test_cfb_header_clsid_flip_refused():
    """c7x-fam2020 11-14 item 332: a 1-bit flip in the CFB header CLSID (bytes 8..23) passed validate and every other check; genuine pair stays clean."""
    src, out = open(MOD[0], 'rb').read(), open(MOD[1], 'rb').read()
    m = {'modified': ['el:159330', 'el:159377']}
    def chk(o):
        a = RvtAdapter(); a._verify_bufs = [src, o]
        try: return [x for x in a.extra_checks(m) if x[0] == 'cfb_header']
        except Exception: return ['raised']      # a container the other checks cannot even parse is a refusal in the real gate
    assert chk(out) == []
    for off in (8, 23, 26, 30, 56):
        bad = bytearray(out); bad[off] ^= 1; assert chk(bytes(bad)), off


@pytest.mark.skipif(not all(os.path.exists(p) for p in MOD), reason='local pair absent')
def test_cfb_dir_entry_flip_refused():
    """c7x-fam2020 11-14 item 332: 1-bit flips in the root directory entry name/CLSID were accepted; genuine pair clean."""
    import struct
    src, out = open(MOD[0], 'rb').read(), open(MOD[1], 'rb').read()
    m = {'modified': ['el:159330', 'el:159377']}
    def chk(o):
        a = RvtAdapter(); a._verify_bufs = [src, o]
        try: return [x for x in a.extra_checks(m) if x[0] == 'cfb_dir_entry']
        except Exception: return ['raised']      # a container the other checks cannot even parse is a refusal in the real gate
    assert chk(out) == []
    base = (struct.unpack_from('<I', out, 48)[0] + 1) * (1 << struct.unpack_from('<H', out, 30)[0])
    for off in (0, 10, 40, 66, 80, 95, 96, 128 + 5, 128 * 7 + 70, 128 * 20 + 100, 128 * 31 + 3):
        bad = bytearray(out); bad[base + off] ^= 1; assert chk(bytes(bad)), off

@pytest.mark.skipif(not all(os.path.exists(p) for p in ADD + MOD + DEL), reason='local pair absent')
@pytest.mark.parametrize('pair,m', [(ADD, {'added': ['el:1028040']}), (MOD, {'modified': ['el:159330', 'el:159377']}), (DEL, {'deleted': ['el:147505', 'el:233172']})])
def test_partition_trailer_flip_refused(tmp_path, pair, m):
    """c7x-fam2020 item 353: a byte flipped inside the zero part of a changed partition's trailer was accepted by every check (Revit 2024 failed to open such files)."""
    import sys; sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab')); import cfb, rvtw
    src, out = open(pair[0], 'rb').read(), open(pair[1], 'rb').read()
    def chk(o):
        a = RvtAdapter(); a._verify_bufs = [src, o]; return [x for x in a.extra_checks(m) if x[0] == 'partition_tail']
    assert chk(out) == []
    a0, b0 = cfb.CFB(src).streams(), cfb.CFB(out).streams()
    k = next(k for k in b0 if k.startswith('Partitions/') and k in a0 and bytes(a0[k].data) != bytes(b0[k].data))
    c = cfb.CFB(out); st = c.streams()[k]; s = rvtw.Stream(bytes(st.data)); pl = bytearray(s.payload); pl[-30] ^= 0xff; st.data = s.build(bytes(pl))
    cfb.write(c, str(tmp_path / 'm.bin')); assert chk(open(tmp_path / 'm.bin', 'rb').read())

@pytest.mark.skipif(not all(os.path.exists(p) for p in MOD + DEL), reason='local pair absent')
@pytest.mark.parametrize('pair,m', [(MOD, {'modified': ['el:159330', 'el:159377']}), (DEL, {'deleted': ['el:147505', 'el:233172']})])
def test_gap_framing_flip_refused(tmp_path, pair, m):
    """c7x-fam2020 item 367: one flipped byte in the framing record of an untouched member (Revit 2024 did not open it) passed every check."""
    import sys; sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab')); import cfb, rvtw, wlpart
    src, out = open(pair[0], 'rb').read(), open(pair[1], 'rb').read()
    def chk(o):
        a = RvtAdapter(); a._verify_bufs = [src, o]; return [x for x in a.extra_checks(m) if x[0] == 'gap_framing']
    assert chk(out) == []
    c = cfb.CFB(out); st = c.streams()['Partitions/13']; s = rvtw.Stream(bytes(st.data)); p = wlpart.Partition(s)
    pl = bytearray(s.payload); pl[p.mem[300]['pos'] - 20] ^= 0xff; st.data = s.build(bytes(pl))
    cfb.write(c, str(tmp_path / 'm.bin')); assert chk(open(tmp_path / 'm.bin', 'rb').read())

@pytest.mark.skipif(not all(os.path.exists(p) for p in ADD + MOD + DEL), reason='local pair absent')
@pytest.mark.parametrize('pair,m,k', [(ADD, {'added': ['el:1028040']}, 'Partitions/20'), (MOD, {'modified': ['el:159330', 'el:159377']}, 'Partitions/13'), (DEL, {'deleted': ['el:147505', 'el:233172']}, 'Partitions/13')])
@pytest.mark.parametrize('idx,back', [(5, 10), (300, 20), (300, 3)])
def test_gap_derived_flip_refused(tmp_path, pair, m, k, idx, back):
    """c7x-fam2020 item 369: a flipped byte in a framing record (length field or constant column) is refused on add, modify and delete outputs."""
    import sys; sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab')); import cfb, rvtw, wlpart
    src, out = open(pair[0], 'rb').read(), open(pair[1], 'rb').read()
    def chk(o):
        a = RvtAdapter(); a._verify_bufs = [src, o]; return [x for x in a.extra_checks(m) if x[0] in ('gap_derived', 'gap_framing')]
    assert chk(out) == []
    c = cfb.CFB(out); st = c.streams()[k]; s = rvtw.Stream(bytes(st.data)); p = wlpart.Partition(s)
    pl = bytearray(s.payload); pl[p.mem[idx]['pos'] - back] ^= 0xff; st.data = s.build(bytes(pl))
    cfb.write(c, str(tmp_path / 'm.bin'))
    r = chk(open(tmp_path / 'm.bin', 'rb').read())
    assert r, 'flip in a framing record between two unchanged members must be refused'
