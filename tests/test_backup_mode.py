"""a backup must never be more permissive than the file it copies (a 0640 drawing must not get a 0664 backup)"""
import os, stat, sys, tempfile, shutil
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from savegate import backup as B


@pytest.mark.skipif(os.name == 'nt', reason='POSIX modes')
def test_backup_not_more_permissive_than_source():
    w = tempfile.mkdtemp(); old = os.umask(0o002)
    try:
        p = os.path.join(w, 'd.dwg'); open(p, 'wb').write(b'x' * 1000); os.chmod(p, 0o640)
        b = B.make_backup(p, 5, None, None)
        assert stat.S_IMODE(os.stat(b).st_mode) & ~0o640 == 0, oct(stat.S_IMODE(os.stat(b).st_mode))
    finally: os.umask(old); shutil.rmtree(w, ignore_errors=True)


@pytest.mark.skipif(os.name == 'nt', reason='POSIX modes')
def test_backup_bytes_not_more_permissive_than_source():
    w = tempfile.mkdtemp(); old = os.umask(0o002)
    try:
        p = os.path.join(w, 'd.dwg'); open(p, 'wb').write(b'x' * 1000); os.chmod(p, 0o600)
        b = B.backup_bytes(p, b'y' * 10)
        assert stat.S_IMODE(os.stat(b).st_mode) & ~0o600 == 0, oct(stat.S_IMODE(os.stat(b).st_mode))
    finally: os.umask(old); shutil.rmtree(w, ignore_errors=True)
