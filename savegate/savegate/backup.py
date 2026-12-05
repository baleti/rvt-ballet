"""Versioned backups next to the file (<dir>/.savegate/), falling back to the user cache dir."""
from .envpath import env_dir
from .envpath import ubytes
import os, stat, re, sys, shutil, time, hashlib
from .ioretry import open_retry, sha256_retry
from .atomic import long_path, sha256_file, fsync_dir, full_fsync, write_temp, commit_temp
from .errors import DiskError, SaveError, Conflict


def _legacy_cache_dir():
    """where versions before 2026-11-02 kept cache-mode backups (a cache location: cleaners and the OS may purge it)"""
    return os.path.join(os.environ.get('XDG_CACHE_HOME', os.path.expanduser('~/.cache')), 'savegate')


def _cache_dir():
    """where cache-mode backups go: a DATA location (backups are the user's only copy of the original, never cache that a cleaner may purge). SAVEGATE_CACHE overrides."""
    if os.environ.get('SAVEGATE_CACHE'): return env_dir('SAVEGATE_CACHE')    # '~' and relative values: one fixed place, not 'wherever the cwd is'
    if os.name == 'nt': return os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')), 'savegate')
    if sys.platform == 'darwin': return os.path.expanduser('~/Library/Application Support/savegate')
    return os.path.join(os.environ.get('XDG_DATA_HOME', os.path.expanduser('~/.local/share')), 'savegate')


def _key(s):
    """case-insensitive file systems (Windows, macOS; macOS also folds Unicode normalisation): every spelling of a name or folder is the same file, so
    backups made under 'Plan.dwg' / 'C:\\Proj' must be found from 'PLAN.DWG' / 'c:\\proj'"""
    if sys.platform in ('win32', 'darwin'):
        import unicodedata
        return unicodedata.normalize('NFC', s).casefold()
    return s


def _cache_sub(d):
    return os.path.join(_cache_dir(), hashlib.sha1(_key(d).encode('utf-8', 'surrogatepass')).hexdigest()[:12])


def _beside_and_cache(path):
    d, n = os.path.split(os.path.abspath(path))
    return [os.path.join(d, '.savegate'), _cache_sub(d)]


def backup_dirs(path):
    """where NEW backups go, in order of preference. SAVEGATE_BACKUPS=cache keeps them only in the user cache (never a '.savegate' folder beside the file: synced project folders, Revit central-model folders)"""
    both = _beside_and_cache(path)
    return both[1:] if os.environ.get('SAVEGATE_BACKUPS', '').lower() == 'cache' else both


def _read_dirs(path):
    """every place a backup of `path` may be: the write dirs plus the other one (switching the mode must not hide older backups)"""
    out = list(backup_dirs(path))
    d0 = os.path.split(os.path.abspath(path))[0]
    old = os.path.join(_cache_dir(), hashlib.sha1(d0.encode('utf-8', 'surrogatepass')).hexdigest()[:12])      # cache folder as named before folder spellings were folded: older backups stay visible
    if old not in out and old != _cache_sub(d0): out.append(old)
    for x in _beside_and_cache(path) + ([os.path.join(_legacy_cache_dir(), hashlib.sha1(os.path.split(os.path.abspath(path))[0].encode('utf-8', 'surrogatepass')).hexdigest()[:12])] if not os.environ.get('SAVEGATE_CACHE') else []):
        if x not in out: out.append(x)
    return out


def _mkdir(bd, platform=None):
    """create the backup folder; on Windows mark a '.savegate' folder hidden (Explorer and sync clients do not list it). Never fails the save."""
    os.makedirs(long_path(bd), exist_ok=True)
    if (platform or sys.platform) == 'win32' and os.path.basename(bd) == '.savegate':
        try:
            import ctypes
            k = ctypes.windll.kernel32; a = k.GetFileAttributesW(bd)
            if a != 0xFFFFFFFF and not a & 2: k.SetFileAttributesW(bd, a | 2)
        except Exception: pass


_STAMP = re.compile(r'^\d{8}-\d{6}-\d{3}-[0-9a-f]{8}(\.part)?$')
_STAMP_END = re.compile(r'\.\d{8}-\d{6}-\d{3}-[0-9a-f]{8}(\.part)?$')


def _bn(path):
    """the name backups are filed under: the file name, or for a name over 200 bytes a shortened one with a hash (name + '.<stamp>-<sha8>' must fit the 255-byte limit)"""
    n = os.path.basename(path)
    if len(ubytes(n)) <= 200: return n
    return ubytes(n)[:60].decode('utf-8', 'ignore') + '~' + hashlib.sha1(n.encode('utf-8', 'surrogatepass')).hexdigest()


def _is_backup_of(x, name):
    """'<name>.<YYYYmmdd-HHMMSS-mmm>-<sha8>[.part]' exactly: 'a.rvt.old' backups never count as backups of 'a.rvt'"""
    m = _STAMP_END.search(x)
    return bool(m) and _key(x[:m.start()]) == _key(name)


def _stamp_of(name, x):
    m = _STAMP_END.search(x)
    return x[m.start() + 1:m.start() + 20] if m else x[len(name) + 1:len(name) + 1 + 19]


def next_stamp(path):
    """'YYYYmmdd-HHMMSS-mmm' of now (local time), but strictly greater than every existing backup stamp of this file: a clock set back or the repeated hour at the end of daylight saving time can never make a new backup look older than an earlier one"""
    n = _bn(path); now = time.strftime('%Y%m%d-%H%M%S') + '-%03d' % (time.time() * 1000 % 1000)
    top = max((_stamp_of(n, x) for _, p, _ in list_backups(path) for x in [os.path.basename(p)]), default='')
    if now > top: return now
    import datetime
    t = datetime.datetime.strptime(top[:15], '%Y%m%d-%H%M%S') + datetime.timedelta(milliseconds=int(top[16:19]) + 1)
    return t.strftime('%Y%m%d-%H%M%S') + '-%03d' % (t.microsecond // 1000)


def list_backups(path):
    """newest first: [(name, full_path, size)]"""
    n = _bn(path); out = []
    for bd in _read_dirs(path):
        try: names = os.listdir(bd)
        except OSError: continue
        for x in names:
            if _is_backup_of(x, n) and not x.endswith('.part'):
                p = os.path.join(bd, x)
                try: out.append((x, p, os.stat(p).st_size))
                except OSError: pass
    out.sort(key=lambda t: (_stamp_of(n, t[0]), t[0]), reverse=True)       # by the stamp in the name (monotonic per file, see next_stamp); file mtimes can be rewritten by sync clients, scanners, cp -p
    return out


def make_backup(path, keep=20, max_bytes=0, expect_sha=None):
    """copy `path` into the backup store, verify by hash, return backup path. Raises DiskError when no store works."""
    src_hash = sha256_retry(path)
    for _n, _p, _sz in list_backups(path)[:1]:      # newest backup already holds exactly these bytes (repeated no-op saves): reuse it instead of filling the history with duplicates
        if _n.endswith('-' + src_hash[:8]):
            try:
                if sha256_file(_p) == src_hash:
                    if expect_sha and src_hash != expect_sha:
                        raise Conflict('%s changed on disk while it was being saved; nothing was replaced (a copy of that version is kept as %s)' % (path, _p))
                    return _p
            except OSError: pass
    stamp = next_stamp(path)
    name = '%s.%s-%s' % (_bn(path), stamp, src_hash[:8])
    last = None
    for bd in backup_dirs(path):
        try:
            _mkdir(bd)
            dst = os.path.join(bd, name); part = dst + '.part'
            with open_retry(path) as a, open(long_path(part), 'wb') as b:
                try: os.fchmod(b.fileno(), stat.S_IMODE(os.fstat(a.fileno()).st_mode) | 0o600)      # never more permissive than the original (a 0640 drawing got a 0664 backup under umask 002)
                except (AttributeError, OSError): pass
                shutil.copyfileobj(a, b, 1 << 22); b.flush(); full_fsync(b.fileno())
            if sha256_file(part) != src_hash:
                os.remove(long_path(part)); raise OSError('backup hash mismatch')
            os.replace(long_path(part), long_path(dst)); fsync_dir(bd)
            _prune(path, keep, max_bytes)
            if expect_sha and src_hash != expect_sha:     # the file changed after the last fingerprint check: keep its copy, refuse to replace it
                raise Conflict('%s changed on disk while it was being saved; nothing was replaced (a copy of that version is kept as %s)' % (path, dst))
            return dst
        except OSError as e:
            last = e
            try: os.remove(long_path(part))
            except (OSError, UnboundLocalError): pass
    raise DiskError('cannot write a backup of %s: %s' % (path, last))


def backup_bytes(path, data):
    """store `data` as a backup of `path` (same naming and hash tag as make_backup, so list/restore/verify work); used to rescue a version that was just replaced"""
    h = hashlib.sha256(data).hexdigest(); stamp = next_stamp(path)
    last = None
    for bd in backup_dirs(path):
        try:
            _mkdir(bd); dst = os.path.join(bd, '%s.%s-%s' % (_bn(path), stamp, h[:8])); part = dst + '.part'
            with open(long_path(part), 'wb') as b:
                try: os.fchmod(b.fileno(), stat.S_IMODE(os.stat(long_path(path)).st_mode) | 0o600)
                except (AttributeError, OSError): pass
                b.write(data); b.flush(); full_fsync(b.fileno())
            os.replace(long_path(part), long_path(dst)); fsync_dir(bd); return dst
        except OSError as e: last = e
    raise DiskError('cannot write a backup of %s: %s' % (path, last))


def sweep_parts(path, older_than=3600):
    """remove leftover '<name>.<stamp>.part' files of THIS document (a crash during a backup write) older than `older_than` s; never touches finished backups."""
    n = _bn(path); now = time.time()
    for bd in _read_dirs(path):
        try: names = os.listdir(bd)
        except OSError: continue
        for x in names:
            if _is_backup_of(x, n) and x.endswith('.part'):
                p = os.path.join(bd, x)
                try:
                    if now - os.stat(p).st_mtime > older_than: os.remove(p)
                except OSError: pass


def _prune(path, keep, max_bytes=0):
    """keep the newest `keep` backups; with max_bytes also drop the oldest until the total fits (the newest is always kept)."""
    sweep_parts(path)
    bl = list_backups(path)
    drop = bl[keep:]
    if keep >= 2 and len(bl) > keep: drop = bl[keep - 1:-1]       # the OLDEST backup is the user's state before the first overwrite: it stays, the newest keep-1 stay with it (c3x-dwgaudit)
    if max_bytes:
        tot = 0
        for i, (name, p, sz) in enumerate(bl[:keep]):
            tot += sz
            if tot > max_bytes and i > 0:
                drop += [b for b in bl[i:keep] if not (keep >= 2 and b is bl[-1])]      # the cap never removes the OLDEST backup (state before the first overwrite)
                break
    for name, p, _ in drop:
        try: os.remove(p)
        except OSError: pass


def verify_backup(p):
    """True when the backup's SHA-256 starts with the 8 hex digits recorded in its file name (written at backup time)."""
    tag = os.path.basename(p).rsplit('-', 1)[-1]
    return len(tag) == 8 and sha256_file(p).startswith(tag)


def restore(path, which=None):
    """restore backup number `which` (0 = newest) over `path`, atomically; the current file is backed up first.
    Returns the backup path used."""
    bl = list_backups(path)
    if not bl: raise SaveError('no backup exists for %s' % path)
    which = which or 0
    if isinstance(which, bool) or not isinstance(which, int) or which < 0: raise SaveError('backup number must be an integer >= 0 (0 = newest), got %r; nothing restored' % (which,))      # c6x-rvtwrite 123: -1 used to pick the OLDEST backup silently, a str raised TypeError
    if which >= len(bl): raise SaveError('backup %d does not exist (%d available)' % (which, len(bl)))
    use = bl[which][1]
    if not verify_backup(use): raise SaveError('backup %s is damaged (hash differs from its recorded hash); not restored, %s untouched' % (use, path))
    try:
        with open(long_path(use), 'rb') as f: data = f.read()      # read and verify BEFORE the safety backup of the current file: that backup can prune this very backup (history at its keep limit)
    except OSError as e: raise SaveError('backup %s cannot be read (%s); not restored, %s untouched' % (use, e, path))
    if not hashlib.sha256(data).hexdigest().startswith(os.path.basename(use).rsplit('-', 1)[-1]): raise SaveError('backup %s changed while it was being read (hash differs from its recorded hash); not restored, %s untouched' % (use, path))      # the bytes that are written are the bytes that were verified, not a second read of a file that may have changed
    if os.path.exists(long_path(path)):
        make_backup(path)
    tmp = None
    try:
        tmp = write_temp(path, data)
        commit_temp(tmp, path, copy_mode_from=path)
    except BaseException as e:
        if tmp:
            try: os.remove(long_path(tmp))      # a failed commit left a model-sized temp file next to the user's file
            except OSError: pass
        if not isinstance(e, OSError): raise
        raise DiskError('restore of %s failed (%s); the current file was backed up first and the chosen backup is unchanged' % (path, e))      # keep mode, group and xattrs of the file being replaced (a plain rename made a 0600 file without its tags)
    return use
