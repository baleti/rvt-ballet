"""DWG source_damage: an in-place SAVE! must not carry a damaged source (flipped bytes inside object records) back to disk. Synthetic: blank templates of the writer library."""
import os, pytest
from savegate.adapters import DwgAdapter
DWGLIB = os.environ.get('SAVEGATE_DWG_LIB') or os.path.expanduser('~/dwg-write')
pytestmark = pytest.mark.skipif(not os.path.exists(DWGLIB + '/templates/blank_2018.dwg'), reason='dwg writer library not present')

def _adapter():
    return DwgAdapter()

@pytest.mark.parametrize('year', ['2000', '2004', '2010', '2018'])
def test_clean_blank_has_no_damage_and_flips_are_found(year):
    buf = open('%s/templates/blank_%s.dwg' % (DWGLIB, year), 'rb').read()
    a = _adapter()
    assert a.source_damage(buf) == []
    flagged = 0
    for pos in range(0x100, len(buf), max(1, len(buf) // 150)):
        b = bytearray(buf); b[pos] ^= 0x40
        try: e = a.source_damage(bytes(b))
        except Exception: continue          # unloadable: the open itself is refused
        flagged += bool(e)
    assert flagged >= 10, flagged


def test_overwrite_of_damaged_source_refused_original_untouched(tmp_path):
    import sys; sys.path.insert(0, DWGLIB)
    import dwgdoc, savegate as sg
    sys.path.insert(0, os.path.dirname(__file__)); from test_savegate import cfg
    buf = open(DWGLIB + '/templates/blank_2000.dwg', 'rb').read()
    a = _adapter(); bad = None
    for pos in range(len(buf) // 2, len(buf), 97):
        b = bytearray(buf); b[pos] ^= 0x40
        try:
            if a.source_damage(bytes(b)): bad = bytes(b); break
        except Exception: continue
    assert bad is not None
    p = tmp_path / 'x.dwg'; p.write_bytes(bad)
    try: doc = sg.open_doc(str(p), None, cfg())
    except Exception: return            # refused at open: fine too
    with doc:
        d = dwgdoc.Doc(bad); d.add_line((0, 0), (1, 1)); out = d.save()
        with pytest.raises(sg.VerifyFailed, match='damaged'): sg.save(doc, out, {})
    assert p.read_bytes() == bad


@pytest.mark.parametrize('year', ['2000', '2010', '2018'])
def test_validate_rejects_output_with_bad_object_crc(year):
    import sys; sys.path.insert(0, DWGLIB)
    import dwgdoc, dwgload
    buf = open('%s/templates/blank_%s.dwg' % (DWGLIB, year), 'rb').read()
    d = dwgdoc.Doc(buf); d.add_line((0, 0), (5, 5)); out = d.save()
    a = _adapter(); a.validate(out)                   # good output passes
    from savegate.errors import VerifyFailed
    hit = 0
    for pos in range(len(out) // 3, len(out), max(1, len(out) // 120)):
        b = bytearray(out); b[pos] ^= 0x40
        try: a.validate(bytes(b))
        except VerifyFailed: hit += 1
        except Exception: pass
    assert hit >= 5, hit


def test_validate_rejects_header_variable_change_outside_handseed():
    import sys, struct, random; sys.path.insert(0, DWGLIB)
    import dwgdoc, dwgfmt
    from savegate.errors import VerifyFailed
    buf = open(DWGLIB + '/templates/blank_2000.dwg', 'rb').read()
    d = dwgdoc.Doc(buf); d.add_line((0, 0), (5, 5)); out = d.save()
    a = _adapter(); a.snapshot_pair(buf, out); a.validate(out)           # unmutated edited output passes (HANDSEED moved)
    _, seek, size = dwgfmt.read_r13_r2000(out)['locators'][0]; sz = struct.unpack_from('<I', out, seek + 16)[0]
    random.seed(1); hit = 0
    for _ in range(40):
        m = bytearray(out); p = seek + 20 + random.randrange(sz); m[p] ^= 1 << random.randrange(8)
        struct.pack_into('<H', m, seek + 20 + sz, dwgfmt.crc16(bytes(m[seek + 16:seek + 20 + sz]), 0xC0C1))      # CRC refreshed: only the content check can catch it
        a = _adapter(); a.snapshot_pair(buf, bytes(m))
        try: a.validate(bytes(m))
        except VerifyFailed: hit += 1
    assert hit >= 35, hit


@pytest.mark.parametrize('year', ['2010', '2018'])
def test_validate_rejects_changed_carried_over_section(year, monkeypatch):
    import sys; sys.path.insert(0, DWGLIB)
    import dwgdoc, dwgload
    from savegate.errors import VerifyFailed
    buf = open('%s/templates/blank_%s.dwg' % (DWGLIB, year), 'rb').read()
    d = dwgdoc.Doc(buf); d.add_line((0, 0), (5, 5)); out = d.save()
    a = _adapter(); a.snapshot_pair(buf, out); a.validate(out)          # untouched sections equal: passes
    names = [n for n in dwgload.F.r2004_open(buf)['sections'] if n not in ('', 'AcDb:AcDbObjects', 'AcDb:Handles', 'AcDb:Header', 'AcDb:Classes')]
    assert names
    real = dwgload.section
    for n in names[:3]:
        def fake(b, info, name, _n=n, _real=real):
            r = bytes(_real(b, info, name))
            return (r[:-1] + bytes([r[-1] ^ 1]) if r else b'x') if name == _n and bytes(b) == out else r
        monkeypatch.setattr(dwgload, 'section', fake)
        a = _adapter(); a.snapshot_pair(buf, out)
        with pytest.raises(VerifyFailed, match='section'): a.validate(out)
        monkeypatch.setattr(dwgload, 'section', real)


@pytest.mark.parametrize('year', ['2000', '2004', '2010', '2018'])
def test_tail_truncation_never_loses_objects_silently(year):
    """Truncating the tail 1..399 bytes: the file is unloadable (open refused), flagged by source_damage, or loads with byte-identical objects (padding only). Never loaded with changed objects and unflagged."""
    import sys; sys.path.insert(0, DWGLIB)
    import dwgdoc
    buf = open('%s/templates/blank_%s.dwg' % (DWGLIB, year), 'rb').read()
    snap = lambda b: {h: bytes(o.raw) for h, o in dwgdoc.Doc(b).objs.items()}
    base = snap(buf); a = _adapter(); same = 0
    for k in range(1, 400, 3):
        b = buf[:-k]
        try: s = snap(b)
        except Exception: continue
        if s == base: same += 1; continue
        try: flagged = bool(a.source_damage(b))
        except Exception: flagged = True
        assert flagged, (year, k)
    assert same > 0


def test_native_crc16_agrees_with_library(monkeypatch):
    sys_ = __import__('sys'); sys_.path.insert(0, DWGLIB)
    import dwgfmt
    ds = os.environ.get('SAVEGATE_DWGFAST_DIR')
    if not ds: pytest.skip('SAVEGATE_DWGFAST_DIR not set')
    sys_.path.insert(0, ds)
    import dwgscene_fast
    rnd = __import__('random').Random(1)
    for n in (0, 1, 2, 17, 255, 4096, 100000):
        b = bytes(rnd.getrandbits(8) for _ in range(n))
        for seed in (0, 0xC0C1, 0xFFFF):
            assert dwgscene_fast.crc16(b, seed) == dwgfmt.crc16(b, seed), (n, seed)


def test_ac1015_verbatim_regions_guard(tmp_path):
    """AC1015 locator 4 payload and the file-header area behind the locator table must equal the source (c4x-perf item 89, AC1015 part)."""
    import sys; sys.path.insert(0, DWGLIB)
    import dwgdoc, dwgfmt, savegate as sg
    sys.path.insert(0, os.path.dirname(__file__)); from test_savegate import cfg
    buf = open(DWGLIB + '/templates/blank_2000.dwg', 'rb').read()
    d = dwgdoc.Doc(buf); h = d.add_line((0, 0), (1, 1)); buf = d.save()
    d = dwgdoc.Doc(buf); n = d.add_line((2, 2), (3, 3)); out = d.save()
    L = dwgfmt.read_r13_r2000(out)['locators']
    assert L[4][2] > 0
    def run(o, name):
        p = tmp_path / name; p.write_bytes(buf)
        return sg.save(sg.open_doc(str(p), None, cfg()), o, {'added': [n]})
    assert run(out, 'a.dwg').ok
    for pos in (L[4][1], 100):
        m = bytearray(out); m[pos] ^= 1
        with pytest.raises(sg.VerifyFailed): run(bytes(m), 'b%d.dwg' % pos)
