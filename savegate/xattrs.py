"""Extended attributes that work on Linux (os.*xattr) AND macOS (no os.*xattr there: libc getxattr/setxattr/listxattr through ctypes).
Used so a rename-replace keeps Finder tags (com.apple.metadata:_kMDItemUserTags), FinderInfo, quarantine, labels, security context. Best effort, never raises."""
import os, sys


def _libc():
    import ctypes, ctypes.util
    return ctypes.CDLL(ctypes.util.find_library('c') or 'libc.dylib', use_errno=True)


def _mac_list(path):
    import ctypes
    c = _libc(); p = os.fsencode(path)
    n = c.listxattr(p, None, 0, 0)
    if n <= 0: return []
    buf = ctypes.create_string_buffer(n)
    n = c.listxattr(p, buf, n, 0)
    return [x.decode('utf-8', 'surrogateescape') for x in buf.raw[:max(n, 0)].split(b'\0') if x]


def _mac_get(path, name):
    import ctypes
    c = _libc(); p = os.fsencode(path); k = name.encode('utf-8', 'surrogateescape')
    c.getxattr.restype = ctypes.c_ssize_t
    n = c.getxattr(p, k, None, 0, 0, 0)
    if n < 0: raise OSError(ctypes.get_errno(), 'getxattr')
    buf = ctypes.create_string_buffer(max(n, 1))
    n = c.getxattr(p, k, buf, n, 0, 0)
    if n < 0: raise OSError(ctypes.get_errno(), 'getxattr')
    return buf.raw[:n]


def _mac_set(path, name, value):
    c = _libc()
    if c.setxattr(os.fsencode(path), name.encode('utf-8', 'surrogateescape'), value, len(value), 0, 0) != 0:
        import ctypes; raise OSError(ctypes.get_errno(), 'setxattr')


def copy_xattrs(src, dst, _impl=None):
    """copy every extended attribute of src onto dst; returns the number copied. `_impl` = (list, get, set) for tests."""
    if sys.platform == 'win32' and _impl is None: return 0
    if _impl is None:
        if sys.platform == 'darwin': _impl = (_mac_list, _mac_get, _mac_set)
        elif hasattr(os, 'listxattr'): _impl = (os.listxattr, os.getxattr, os.setxattr)
        else: return 0
    n = 0
    try:
        for k in _impl[0](src):
            try: _impl[2](dst, k, _impl[1](src, k)); n += 1
            except OSError: pass
    except (OSError, AttributeError): pass
    return n
