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
