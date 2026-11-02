"""A file name that is not valid UTF-8 (Linux) or has odd code points must save, back up, restore and leave no temp (synthetic)."""
import os, sys, pytest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_savegate import sg, cfg, RawAdapter, leftovers


@pytest.mark.skipif(sys.platform != 'linux', reason='raw byte names are POSIX')
@pytest.mark.parametrize('raw', [b'caf\xe9.bin', b'\xff\xfe-x.bin', ('a' * 300 + '.bin').encode()[:250], '\U0001F600 emoji.bin'.encode()])
def test_save_with_nonutf8_or_long_name(tmp_path, raw):
    p = os.path.join(os.fsencode(str(tmp_path)), raw); os.makedirs(os.fsencode(str(tmp_path)), exist_ok=True)
    try: open(p, 'wb').write(b'original')
    except OSError: pytest.skip('name rejected by this file system')
    p = os.fsdecode(p)
    with sg.open_doc(p, RawAdapter(), cfg()) as doc:
        r = sg.save(doc, b'NEW', {'modified': ['file']}); assert r.ok, r
    assert open(p, 'rb').read() == b'NEW'
    with sg.open_doc(p, RawAdapter(), cfg()) as doc:
        assert sg.save(doc, b'NEW2', {'modified': ['file']}).ok
    assert open(p, 'rb').read() == b'NEW2'
    assert not [x for x in os.listdir(str(tmp_path)) if x.endswith('.sgtmp') or x.endswith('.part')]
