"""87: Windows: the '.savegate' backup folder gets the hidden attribute (fake kernel32); other folders and other platforms are left alone; a failing API never breaks the backup."""
import os, sys, types
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from savegate import backup as B


class K:
    def __init__(self, fail=False): self.attrs = {}; self.fail = fail
    def GetFileAttributesW(self, p):
        if self.fail: raise OSError('boom')
        return self.attrs.get(p, 16)
    def SetFileAttributesW(self, p, a): self.attrs[p] = a; return 1


def _fake(monkeypatch, k):
    import ctypes
    monkeypatch.setattr(ctypes, 'windll', types.SimpleNamespace(kernel32=k), raising=False)


def test_hidden_set_only_for_savegate_dir(tmp_path, monkeypatch):
    k = K(); _fake(monkeypatch, k)
    B._mkdir(str(tmp_path / '.savegate'), 'win32'); B._mkdir(str(tmp_path / 'other'), 'win32'); B._mkdir(str(tmp_path / 'x' / '.savegate'), 'linux')
    assert k.attrs == {str(tmp_path / '.savegate'): 16 | 2}
    assert (tmp_path / '.savegate').is_dir() and (tmp_path / 'other').is_dir()


def test_api_failure_is_harmless(tmp_path, monkeypatch):
    _fake(monkeypatch, K(fail=True)); B._mkdir(str(tmp_path / '.savegate'), 'win32'); assert (tmp_path / '.savegate').is_dir()
