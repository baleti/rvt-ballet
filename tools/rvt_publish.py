"""Publish a finished build as its output name without ever replacing a file that appeared meanwhile.
c3x-opusdiag 2026-11-28: tools checked 'output exists' once at the START and later os.replace()d unconditionally, so a file
created at that path during the minutes-long build (another run, the user, a sync client) was silently destroyed.
publish_new() is the savegate link_new rule (hard link = atomic create-if-absent; fallback O_EXCL claim + replace)."""
import os


class OutputExists(Exception):
    pass


def publish_new(tmp, dest, overwrite=False):
    """move tmp to dest; with overwrite=False refuse (OutputExists, tmp kept for the caller to remove) if dest exists now"""
    if overwrite:
        os.replace(tmp, dest); return
    try:
        os.link(tmp, dest)
    except FileExistsError:
        raise OutputExists(dest)
    except OSError:      # no hard links on this file system: claim the name exclusively, then replace our own placeholder
        try: os.close(os.open(dest, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
        except FileExistsError: raise OutputExists(dest)
        try: os.replace(tmp, dest)
        except BaseException:
            try: os.remove(dest)      # our empty placeholder, never somebody's data
            except OSError: pass
            raise
        return
    os.remove(tmp)
