"""A candidate that makes the adapter's parser raise (AssertionError, struct.error, IndexError) is refused as VerifyFailed, original intact, no temp litter (synthetic)."""
import os, sys, struct, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate.adapters import RawAdapter


class Boom(RawAdapter):
    def __init__(self, exc): self.exc = exc
    def snapshot(self, buf):
        if buf == b'candidate': raise self.exc
        return super().snapshot(buf)


@pytest.mark.parametrize('exc', [AssertionError(), struct.error('unpack requires a buffer of 436 bytes'), IndexError('x'), KeyError('k')])
def test_parser_crash_is_verifyfailed(tmp_path, monkeypatch, exc):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    p = tmp_path / 'a.bin'; p.write_bytes(b'original')
    with sg.open_doc(str(p), Boom(exc), sg.Config(allow_overwrite=True, require_gate=False)) as doc:
        with pytest.raises(sg.VerifyFailed) as ei: sg.save(doc, b'candidate', {'modified': ['file']})
    assert type(exc).__name__ in str(ei.value)
    assert p.read_bytes() == b'original'
    assert sorted(f for f in os.listdir(tmp_path) if f not in ('c', 'j', '.savegate')) == ['a.bin']
