"""Windows: a rename-replace creates a NEW file, which has none of the old file's FILE ATTRIBUTES (Hidden, System, Not-content-indexed, Archive) and none of its
NTFS alternate data streams (Zone.Identifier = 'downloaded from the internet', OneDrive/Explorer metadata). Copy both from the file being replaced.
Best effort, never raises, and the READONLY bit is NOT copied here (atomic.commit_temp handles it). Only active on win32; `_impl` injects fakes for tests."""
import os, sys

_COPY = 0x2 | 0x4 | 0x20 | 0x2000       # HIDDEN | SYSTEM | ARCHIVE | NOT_CONTENT_INDEXED
_SKIP_STREAMS = ('::$DATA',)


def _lp(p):
    p = os.path.abspath(p)
    return p if p.startswith('\\\\?\\') else ('\\\\?\\UNC\\' + p[2:] if p.startswith('\\\\') else '\\\\?\\' + p)


def _win_get_attrs(path):
    import ctypes
    k = ctypes.WinDLL('kernel32', use_last_error=True); k.GetFileAttributesW.restype = ctypes.c_uint32
    v = k.GetFileAttributesW(_lp(path))
    if v == 0xFFFFFFFF: raise OSError(ctypes.get_last_error(), 'GetFileAttributesW')
    return v


def _win_set_attrs(path, v):
    import ctypes
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    if not k.SetFileAttributesW(_lp(path), ctypes.c_uint32(v)): raise OSError(ctypes.get_last_error(), 'SetFileAttributesW')


def _win_streams(path):
    """names of the alternate data streams (':Zone.Identifier:$DATA' style) of path, via FindFirstStreamW"""
    import ctypes
    from ctypes import wintypes
    class WIN32_FIND_STREAM_DATA(ctypes.Structure): _fields_ = [('StreamSize', ctypes.c_longlong), ('cStreamName', ctypes.c_wchar * 296)]
    k = ctypes.WinDLL('kernel32', use_last_error=True); k.FindFirstStreamW.restype = wintypes.HANDLE
    d = WIN32_FIND_STREAM_DATA(); h = k.FindFirstStreamW(_lp(path), 0, ctypes.byref(d), 0); out = []
    if h in (None, wintypes.HANDLE(-1).value, 0xFFFFFFFFFFFFFFFF, -1): return out
    try:
        while True:
            if d.cStreamName not in _SKIP_STREAMS: out.append(d.cStreamName)
            if not k.FindNextStreamW(wintypes.HANDLE(h), ctypes.byref(d)): break
    finally: k.FindClose(wintypes.HANDLE(h))
    return out


def _stream_read(path, name):
    with open(_lp(path) + name.replace(':$DATA', ''), 'rb') as f: return f.read()


def _stream_write(path, name, data):
    with open(_lp(path) + name.replace(':$DATA', ''), 'wb') as f: f.write(data)


def copy_win_meta(src, dst, _impl=None):
    """returns (attrs_copied, streams_copied). `_impl` = ((get_attrs, set_attrs), (list_streams, read, write)) for tests"""
    if _impl is None:
        if sys.platform != 'win32': return (0, 0)
        _impl = ((_win_get_attrs, _win_set_attrs), (_win_streams, _stream_read, _stream_write))
    (ga, sa), (ls, rd, wr) = _impl; a = s = 0
    try:
        old = ga(src); new = ga(dst); want = (new & ~_COPY) | (old & _COPY)
        if want != new: sa(dst, want); a = 1
    except Exception: pass
    try:
        for name in ls(src):
            try: wr(dst, name, rd(src, name)); s += 1
            except Exception: pass
    except Exception: pass
    return (a, s)
