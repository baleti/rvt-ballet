"""A file that changes while a cold query reads it (Revit saving in place): the query must never print a half-old half-new answer as if it were fine.
RVT_Q_RETRIES=0 -> exit 75 (file changed during read); RVT_Q_RETRIES=2 with ONE change -> the retry answers, output identical to an undisturbed run.
PUBLIC Autodesk sample copied to tmp (skipped when the corpus is absent). One worker keeps the query slow enough for the touch to land mid-read.
Run: python -m pytest tests/test_fastquery_changing_file.py"""
import os, shutil, subprocess, sys, time
import pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.expanduser('~/rvt-research/corpus/2022/35_rme_advanced_sample_project.rvt')


def start(path, retries):
    env = dict(os.environ, RVT_Q_WORKERS='1', RVT_Q_RETRIES=str(retries))
    return subprocess.Popen([sys.executable, '-m', 'rvtballet.fastquery', 'sheets', path, '--json'], cwd=ROOT, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def test_change_during_read(tmp_path):
    if not os.path.exists(SRC): pytest.skip('public corpus missing')
    p = str(tmp_path / 'm.rvt'); shutil.copy(SRC, p)
    t = time.time(); base = start(p, 0); bo, be = base.communicate(timeout=600); dur = time.time() - t
    assert base.returncode == 0, be[-300:]
    if dur < 1.0: pytest.skip('query too fast (%.2fs) to hit with a mid-read change' % dur)
    q = start(p, 0); time.sleep(min(0.4, dur / 3)); os.utime(p, ns=(1, int(time.time() * 1e9)))
    out, err = q.communicate(timeout=600)
    assert q.returncode == 75, (q.returncode, err[-300:])          # never an answer built from a file that moved
    r = start(p, 2); time.sleep(min(0.4, dur / 3)); os.utime(p, ns=(1, int(time.time() * 1e9) + 7))
    out, err = r.communicate(timeout=600)
    assert r.returncode == 0, (r.returncode, err[-300:])
    assert out == bo


def _slow_base(tmp_path):
    if not os.path.exists(SRC): pytest.skip('public corpus missing')
    p = str(tmp_path / 'm.rvt'); shutil.copy(SRC, p)
    t = time.time(); base = start(p, 0); bo, be = base.communicate(timeout=600); dur = time.time() - t
    assert base.returncode == 0, be[-300:]
    if dur < 1.0: pytest.skip('query too fast (%.2fs) to hit with a mid-read change' % dur)
    return p, bo, dur


def test_atomic_replace_during_read(tmp_path):
    """savegate / Revit style save: a new file renamed over the path (new inode) while the query holds the old one open."""
    p, bo, dur = _slow_base(tmp_path)
    new = str(tmp_path / 'new.rvt'); shutil.copy(p, new)
    q = start(p, 0); time.sleep(min(0.4, dur / 3)); os.replace(new, p)
    out, err = q.communicate(timeout=600)
    assert q.returncode == 75, (q.returncode, err[-300:])
    new = str(tmp_path / 'new2.rvt'); shutil.copy(p, new)
    r = start(p, 2); time.sleep(min(0.4, dur / 3)); os.replace(new, p)
    out, err = r.communicate(timeout=600)
    assert r.returncode == 0, (r.returncode, err[-300:])
    assert out == bo


def test_bytes_rewritten_in_place_during_read(tmp_path):
    """in-place overwrite of 64 KB in the middle (same size), the same bytes written back: mtime moves, content equal."""
    p, bo, dur = _slow_base(tmp_path)
    size = os.path.getsize(p)
    q = start(p, 0); time.sleep(min(0.4, dur / 3))
    with open(p, 'r+b') as fh:
        fh.seek(size // 2); blk = fh.read(65536); fh.seek(size // 2); fh.write(blk)
    out, err = q.communicate(timeout=600)
    assert q.returncode == 75, (q.returncode, err[-300:])


def test_retries_exhausted_when_file_keeps_changing(tmp_path):
    """a file that is rewritten all the time (Revit autosaving in a loop): after RVT_Q_RETRIES attempts the query ends with 75 and prints NO answer."""
    import threading
    p, bo, dur = _slow_base(tmp_path)
    stop = threading.Event()
    def toucher():
        k = 0
        while not stop.is_set():
            k += 1; os.utime(p, ns=(1, int(time.time() * 1e9) + k)); time.sleep(0.15)
    th = threading.Thread(target=toucher); th.start()
    try:
        q = start(p, 2); out, err = q.communicate(timeout=900)
    finally:
        stop.set(); th.join()
    assert q.returncode == 75, (q.returncode, err[-300:])
    assert out.strip() == ''


def test_truncated_during_read(tmp_path):
    """a saver shrinks/truncates the file while the query reads it (mmap pages past the new end: SIGBUS risk). Acceptable: exit 75 or a plain error exit,
    never a signal death (negative rc), never a Traceback, never an answer on stdout."""
    p, bo, dur = _slow_base(tmp_path)
    size = os.path.getsize(p)
    q = start(p, 0); time.sleep(min(0.4, dur / 3)); os.truncate(p, size // 3)
    out, err = q.communicate(timeout=600)
    assert q.returncode in (1, 75), ('expected exit 1 (not a complete .rvt) or 75 (changed during read); a signal death is negative', q.returncode, err[-300:])
    assert 'Traceback' not in err, err[-600:]
    assert out == '', ('an answer was printed for a file that was truncated mid-read', out[:200])
