"""directory overrides from the environment (SAVEGATE_CACHE, SAVEGATE_JOURNAL): '~' is expanded and a relative value is resolved ONCE, against the cwd of the first use,
so a later chdir (server, worker, test) cannot move the backup store or the journal and make existing backups look gone."""
import os
_PINNED = {}


def env_dir(name):
    v = os.environ.get(name)
    if not v: return None
    k = (name, v)
    if k not in _PINNED: _PINNED[k] = os.path.abspath(os.path.expanduser(v))
    return _PINNED[k]


def ubytes(s):
    """UTF-8 bytes of a file name that may hold lone surrogates: Linux undecodable bytes arrive as U+DC80..U+DCFF (surrogateescape); Windows invalid UTF-16 as any lone surrogate (surrogatepass)"""
    try: return s.encode('utf-8', 'surrogateescape')
    except UnicodeEncodeError: return s.encode('utf-8', 'surrogatepass')
