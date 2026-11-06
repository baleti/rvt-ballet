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
