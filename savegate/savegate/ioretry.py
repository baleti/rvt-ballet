"""Open/read helpers that wait out a transient sharing violation (Windows antivirus, indexer, backup or sync client holding the file for a moment).
POSIX permission errors are retried too, but only for about a second in total, then raised as before."""
import os, time, hashlib
from .atomic import long_path


def open_retry(path, mode='rb', tries=8, delay=0.02, _sleep=time.sleep):
    d = delay
    for i in range(tries):
        try:
            return open(long_path(path), mode)
        except PermissionError:
            if i == tries - 1: raise
            _sleep(d); d = min(d * 2, 0.5)


def read_bytes(path):
    with open_retry(path) as f: return f.read()


def sha256_retry(path, bufsize=1 << 22):
    h = hashlib.sha256()
    with open_retry(path) as f:
        while True:
            b = f.read(bufsize)
            if not b: break
            h.update(b)
    return h.hexdigest()
