"""Destination file-name checks, before any lock or temp file exists (library level; the apps have their own copy)."""
import os, sys
from .errors import SaveError

WIN_RESERVED = {'CON', 'PRN', 'AUX', 'NUL'} | {'COM%d' % i for i in range(1, 10)} | {'LPT%d' % i for i in range(1, 10)} | {p + c for p in ('COM', 'LPT') for c in '\u00b9\u00b2\u00b3'} | {'CONIN$', 'CONOUT$'}    # superscript digits and the console handles are reserved too (Windows docs)


def check_name(dst, platform=None):
    platform = platform or sys.platform
    b = os.path.basename(dst)
    if not b or any(ord(c) < 32 for c in b): raise SaveError('invalid file name: ' + repr(b))
    if os.path.basename(os.path.dirname(os.path.abspath(dst))) == '.savegate': raise SaveError('the .savegate folder holds the backups; choose another folder for the copy')
    n = len(b.encode('utf-8', 'surrogateescape'))
    if platform == 'darwin':
        import unicodedata
        n = max(n, len(unicodedata.normalize('NFD', b).encode('utf-8', 'surrogateescape')))      # macOS stores names decomposed: accented letters take 2-3 bytes more each
    if n > 220: raise SaveError('file name too long (%d bytes; at most 220 so that the lock name fits the 255 byte limit of most file systems)' % n)
    if platform == 'win32':
        if any(c in b for c in '<>:"|?*'): raise SaveError('the file name contains a character Windows does not allow (< > : " | ? *): ' + b)
        if b != b.rstrip('. '): raise SaveError('Windows would silently drop the trailing dot or space of the file name: ' + b)
        if b.split('.')[0].rstrip().upper() in WIN_RESERVED: raise SaveError('reserved Windows device name: ' + b)
        if len(b) > 255: raise SaveError('file name longer than 255 characters')
