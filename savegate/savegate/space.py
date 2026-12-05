"""Free-space preflight: refuse BEFORE writing a multi-GB temp copy or backup that cannot fit (the later ENOSPC path is also safe, this just fails fast and cheaply)."""
import os, shutil
from .errors import DiskError

SLACK = 1 << 20


def _free(d):
    while d and not os.path.isdir(d):
        p = os.path.dirname(d)
        if p == d: break
        d = p
    try: return shutil.disk_usage(d or '.').free
    except OSError: return None      # unknown: do not block


def preflight(path, new_size, old_size, backup_dirs):
    """temp copy goes next to `path`; the backup goes to the first of `backup_dirs` that has room. Raises DiskError."""
    d = os.path.dirname(os.path.abspath(path))
    f = _free(d)
    if f is not None and f < new_size + SLACK:
        raise DiskError('not enough free space next to %s for the new version (%d bytes needed, %d free); nothing was written' % (path, new_size + SLACK, f))
    frees = [_free(b) for b in backup_dirs]
    if frees and all(x is not None and x < old_size + SLACK for x in frees):
        raise DiskError('not enough free space for a backup of %s (%d bytes needed); nothing was written' % (path, old_size + SLACK))
