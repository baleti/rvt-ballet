"""savegate engine: open_doc / save_as / save / restore with verify, backup, lock, journal."""
import os, json, time, hashlib
from dataclasses import dataclass, field
from . import atomic
from .atomic import long_path, sha256_file
from .errors import *
from .guard import fingerprint, check_unchanged, Lock
from .backup import make_backup, restore as _restore, list_backups
from .journal import Journal
from .adapters import pick_adapter


@dataclass
class Config:
    allow_overwrite: bool = False     # SAVE! gate 1 (user config)
    require_gate: bool = True         # SAVE! gate 2 (oracle matrix green for this format/version)
    backup_keep: int = 20
    backup_max_bytes: int = 0         # 0 = unlimited; else drop the oldest backups beyond this total (the newest is always kept)
    gate_file: str = None             # default: <cache>/gate.json or $SAVEGATE_GATE
    journal_dir: str = None
    verify: bool = True
    allow_readonly: bool = False      # overwrite a read-only target (the flag/mode is kept)


@dataclass
class SaveResult:
    ok: bool; dest: str; backup: str; size: int; sha256: str; report: dict; elapsed: float; version: str = ''


from .gatepath import gate_path


def gate_open(fmt, version, cfg):
    p = cfg.gate_file or gate_path()
    try:
        with open(p, encoding='utf-8-sig') as f: g = json.load(f)      # Notepad on Windows writes a BOM
    except (OSError, ValueError):
        return False
    f = g.get(fmt) if isinstance(g, dict) else None
    if not isinstance(f, dict): return False                       # any other shape is a closed gate, never an exception
    return f.get(version) == 'open' or f.get('*') == 'open'


class Doc:
    def __init__(self, path, buf, adapter, version, fp, cfg, journal=None):
        self.path = os.path.abspath(path); self.buf = buf; self.adapter = adapter; self.version = version
        self.fingerprint = fp; self.cfg = cfg; self.journal = journal

    def close(self, clean=True):
        if self.journal: self.journal.close(done=clean); self.journal = None

    def __enter__(self): return self
    def __exit__(self, t, v, tb): self.close(clean=t is None)


def open_doc(path, adapter=None, cfg=None, journal=True):
    cfg = cfg or Config()
    path = os.path.realpath(path)      # a symlink/junction to the drawing: edit the real file, keep the link (rename would replace the link itself)
    from .ioretry import read_bytes
    for _try in range(5):      # stat before AND after the read: a file replaced/appended during the read must not get the NEW mtime paired with the OLD bytes
        st0 = os.stat(long_path(path)); buf = read_bytes(path); st = os.stat(long_path(path))
        if (st0.st_size, st0.st_mtime_ns) == (st.st_size, st.st_mtime_ns) and len(buf) == st.st_size: break
        time.sleep(0.2 * (_try + 1))
    else: raise Conflict('%s changed while it was being loaded (still being saved by another program?): nothing was loaded' % os.path.basename(path))
    from .guard import Fingerprint
    fp = Fingerprint(len(buf), st.st_mtime_ns, hashlib.sha256(buf).hexdigest())
    ad, ver = pick_adapter(buf, adapter)
    atomic.sweep_stale_temps(os.path.dirname(os.path.abspath(path)))
    j = Journal(path, cfg.journal_dir) if journal else None
    return Doc(path, buf, ad, ver, fp, cfg, j)


def _verify(doc, new_bytes, manifest):
    ad = doc.adapter
    a, b = ad.snapshot_pair(doc.buf, new_bytes) if hasattr(ad, 'snapshot_pair') else (ad.snapshot(doc.buf), ad.snapshot(new_bytes))
    mod, add, dele = ad.expand(manifest) if hasattr(ad, 'expand') else (set(manifest.get('modified', ())), set(manifest.get('added', ())), set(manifest.get('deleted', ())))
    se = ad.side_effects(manifest) if hasattr(ad, 'side_effects') else set()
    mod = mod | se; add = add | se; dele = dele | se
    allowed_mod = mod
    bad = []
    for k in a.keys() | b.keys():
        if k in a and k in b:
            if a[k] != b[k] and k not in mod: bad.append(('changed', k))
        elif k in a:
            if k not in dele: bad.append(('lost', k))
        else:
            if k not in add: bad.append(('unexpected', k))
    ad._verify_bufs = (doc.buf, new_bytes)      # extra_checks must not depend on an in-process snapshot (the RVT snapshot may run in a worker process, so adapter-side buffers are empty)
    if hasattr(ad, 'extra_checks'): bad += ad.extra_checks(manifest) or []
    bad += [('delete_not_applied', k) for k in manifest.get('must_delete', ()) if isinstance(k, str) and k in b]        # string keys (RVT elements): a requested deletion that is still in the output
    missing = [('not_modified', k) for k in allowed_mod if k in a and k in b and a[k] == b[k]]  # informational
    rep = dict(objects_src=len(a), objects_out=len(b), unexpected=bad[:50], n_unexpected=len(bad), declared_noop=missing[:50])
    if bad:
        raise VerifyFailed('verify failed: %d differences outside the declared edit (first: %s)' % (len(bad), bad[0]), rep)
    ver = ad.validate(new_bytes)    # structure checks (raises on failure)
    rep['validate'] = ver or 'ok'
    return rep


def _produce(doc, new_bytes, manifest, dest, verify):
    """write temp, verify the bytes AS READ BACK FROM DISK; returns (tmp, report)"""
    manifest = manifest or {}; T = {}; t = time.time()
    try:
        tmp = atomic.write_temp(dest, new_bytes)
    except OSError as e:
        raise DiskError('cannot write temp file next to %s: %s' % (dest, e)) from e
    try:
        T['write_tmp'] = time.time() - t; t = time.time()
        with open(long_path(tmp), 'rb') as f: back = f.read()
        if back != new_bytes: raise DiskError('read-back of temp file differs (short write?)')
        T['readback'] = time.time() - t; t = time.time()
        try: rep = _verify(doc, back, manifest) if verify else {'verify': 'skipped'}
        except SaveError: raise
        except MemoryError: raise
        except Exception as e:
            if type(e).__name__ == 'TooBig': raise      # resource refusal of the host app (maps to 507 too_big, UI offers limited verification): not a parse failure (c1x-rvtdiff 60)
            # a grossly damaged candidate can break the parser itself (AssertionError, struct.error): classify, never leak
            raise VerifyFailed('the new file could not be parsed for verification (%s: %s); nothing was written' % (type(e).__name__, str(e)[:120])) from e
        T['verify'] = time.time() - t; rep['timing'] = T
    except BaseException:
        try: os.remove(long_path(tmp))
        except OSError: pass
        raise
    return tmp, rep


def _finish_check(dest, new_bytes):
    h = sha256_file(dest)
    if h != hashlib.sha256(new_bytes).hexdigest():
        raise DiskError('destination content differs after rename (filesystem problem): %s' % dest)
    return h


def save_as(doc, new_bytes, dest, manifest=None, overwrite=False, verify=None):
    try:
        return _save_as(doc, new_bytes, dest, manifest, overwrite, verify)
    except OSError as e:
        raise DiskError('save failed, nothing was written: %s' % e) from e


def _check_writable_target(path, cfg):
    if not cfg.allow_readonly and os.path.exists(long_path(path)) and atomic.is_readonly(path):
        raise ReadOnlyTarget('%s is read-only: clear the flag, choose Save As, or set allow_readonly' % path)


def _same_target(dest, doc_path):
    """dest is the loaded file under another spelling (symlink, junction, other case or 8.3 name on Windows/macOS): that is a SAVE!, with gate, lock, conflict check and backup.
    Hard links are different names of the same data but a different path: not treated as the same target."""
    if os.path.abspath(dest) == doc_path: return True
    try: return os.path.normcase(os.path.realpath(dest)) == os.path.normcase(doc_path)
    except OSError: return False


def _save_as(doc, new_bytes, dest, manifest, overwrite, verify):
    t0 = time.time(); verify = doc.cfg.verify if verify is None else verify
    from .names import check_name
    check_name(dest)
    dest = os.path.abspath(dest)
    if overwrite and not _same_target(dest, doc.path): _check_writable_target(dest, doc.cfg)
    if not overwrite and os.path.exists(long_path(dest)): raise Exists('%s exists' % dest)
    if overwrite and _same_target(dest, doc.path):
        return _save(doc, new_bytes, manifest, False, verify)
    if doc.journal: doc.journal.log('save_as_begin', dest=dest, size=len(new_bytes))
    tmp, rep = _produce(doc, new_bytes, manifest, dest, verify)
    if hasattr(doc.adapter, 'source_damage'):
        dm = doc.adapter.source_damage(doc.buf)
        if dm: rep.setdefault('warnings', []).append('the SOURCE file is damaged (%d problem(s), first: %s); the copy carries the same damage and is not confirmed to open in the application' % (len(dm), dm[0]))
    backup = None
    try:
        if overwrite and os.path.exists(long_path(dest)):      # c6x-rvtwrite 117: without overwrite a file that appeared during the (long) verify must not be replaced: link_new refuses it
            backup = make_backup(dest, doc.cfg.backup_keep, doc.cfg.backup_max_bytes)
            atomic.commit_temp(tmp, dest)
        else:
            if os.name != 'nt':      # c6x-rvtwrite 119: a NEW file gets the normal umask mode, not mkstemp's private 0600
                um = os.umask(0); os.umask(um)
                try: os.chmod(long_path(tmp), 0o666 & ~um)
                except OSError: pass
            atomic.link_new(tmp, dest)
    except FileExistsError:
        try: os.remove(long_path(tmp))
        except OSError: pass
        raise Exists('%s exists' % dest)
    except BaseException:
        try: os.remove(long_path(tmp))
        except OSError: pass
        raise
    try: h = _finish_check(dest, new_bytes)
    except OSError as e:      # c6x-rvtread 469: the rename already happened; save_as() would report 'nothing was written'
        if isinstance(e, DiskError): raise
        raise DiskError('the file %s WAS written but could not be read back to verify it (%s); check it before use' % (dest, e))
    if doc.journal: doc.journal.log('save_as_done', dest=dest, sha256=h)
    return SaveResult(True, dest, backup, len(new_bytes), h, rep, time.time() - t0, doc.version)


def save(doc, new_bytes, manifest=None, force=False, verify=None):
    try:
        return _save(doc, new_bytes, manifest, force, verify)
    except OSError as e:
        raise DiskError('save failed, original untouched: %s' % e) from e


def _save(doc, new_bytes, manifest, force, verify):
    """overwrite doc.path. Original is backed up first; verify failure/conflict/IO error leaves it untouched."""
    t0 = time.time(); cfg = doc.cfg; verify = cfg.verify if verify is None else verify
    if not cfg.allow_overwrite: raise OverwriteDisabled('overwrite is disabled in the config (use SAVEAS)')
    fmt = doc.adapter.name
    if cfg.require_gate and not gate_open(fmt, doc.version, cfg):
        raise GateClosed('overwrite of %s %s is not enabled: the oracle test matrix is not green' % (fmt, doc.version))
    _check_writable_target(doc.path, cfg)
    if hasattr(doc.adapter, 'source_damage'):
        dm = doc.adapter.source_damage(doc.buf)
        if dm: raise VerifyFailed('the file is damaged (%d problem(s), first: %s); overwrite refused, the file was not touched. Use SAVE AS to write a copy.' % (len(dm), dm[0]), dict(source_damage=dm[:20]))
    with Lock(doc.path):
        atomic.sweep_own_temps(doc.path)       # orphans of a killed earlier save of this file
        if not force: check_unchanged(doc.path, doc.fingerprint)
        if doc.journal: doc.journal.log('save_begin', size=len(new_bytes))
        from . import space, backup as _bk
        space.preflight(doc.path, len(new_bytes), len(doc.buf), _bk.backup_dirs(doc.path))
        tmp, rep = _produce(doc, new_bytes, manifest, doc.path, verify)
        try:
            if not force: check_unchanged(doc.path, doc.fingerprint, rehash=True)   # last check right before rename
            tb = time.time(); backup = make_backup(doc.path, cfg.backup_keep, cfg.backup_max_bytes, None if force else doc.fingerprint.sha256); rep.setdefault('timing', {})['backup'] = time.time() - tb
            if not force: check_unchanged(doc.path, doc.fingerprint, rehash=False)   # size+mtime re-stat after the backup (hash only if mtime moved): closes the window on Windows where the old-handle rescue below does not exist
            if not os.path.isfile(long_path(backup)) or os.path.getsize(long_path(backup)) != os.path.getsize(long_path(doc.path)):     # the backup must still be there, whole, right before the original is replaced (no verified backup = no overwrite)
                raise DiskError('the backup %s is missing or incomplete just before the replace; nothing was replaced, the file was not touched' % backup)
            if doc.journal: doc.journal.log('commit', backup=backup)
            old = None
            if os.name != 'nt' and not force:
                try: old = open(long_path(doc.path), 'rb')          # keeps the replaced version readable after the rename (POSIX)
                except OSError: old = None
            try: nlink = os.stat(long_path(doc.path)).st_nlink
            except OSError: nlink = 1
            if nlink > 1:         # rename gives this name a new file; the other hard links keep the old content (snapshots stay intact, but they no longer follow the edit)
                rep.setdefault('warnings', []).append('%s had %d hard links; the saved file is a new file, the other names still show the previous content' % (doc.path, nlink))
            tb = time.time(); atomic.commit_temp(tmp, doc.path, copy_mode_from=doc.path, keep_readonly=cfg.allow_readonly); rep['timing']['commit'] = time.time() - tb
            if old is not None:
                with old:
                    prev = old.read()
                if not os.path.isfile(long_path(backup)):      # the backup vanished between its verification and the rename: the held handle still has the old bytes, store them again
                    from .backup import backup_bytes as _bb
                    try: nb = _bb(doc.path, prev); rep.setdefault('warnings', []).append('the backup %s disappeared during the save; the previous version was stored again as %s' % (backup, nb)); backup = nb
                    except Exception as e3: rep.setdefault('warnings', []).append('the backup %s disappeared during the save and could not be re-created (%s)' % (backup, e3))
                if hashlib.sha256(prev).hexdigest() != doc.fingerprint.sha256 and doc.fingerprint.sha256:     # changed in the last milliseconds before the rename
                    from .backup import backup_bytes
                    rep.setdefault('warnings', []).append('another program changed %s in the last moment before it was replaced; that version is kept as backup %s (RESTORE brings it back)' % (doc.path, backup_bytes(doc.path, prev)))
            if old is None and not os.path.isfile(long_path(backup)) and doc.fingerprint.sha256 and hashlib.sha256(doc.buf).hexdigest() == doc.fingerprint.sha256:     # no held handle (Windows): the loaded bytes were proven equal to the file by the rehash right before the rename
                from .backup import backup_bytes as _bb2
                try: nb = _bb2(doc.path, doc.buf); rep.setdefault('warnings', []).append('the backup %s disappeared during the save; the previous version was stored again as %s' % (backup, nb)); backup = nb
                except Exception as e4: rep.setdefault('warnings', []).append('the backup %s disappeared during the save and could not be re-created (%s)' % (backup, e4))
        except BaseException:
            try: os.remove(long_path(tmp))
            except OSError: pass
            raise
        try: h = _finish_check(doc.path, new_bytes)
        except (DiskError, OSError) as e:      # the file on disk is not what was verified (or cannot be read back after the rename, c6x-rvtread 468): put the backup back rather than leave it
            try: _restore(doc.path, None); msg = 'the previous version was restored from its backup'
            except Exception as e2: msg = 'RESTORE FAILED (%s); backup: %s' % (e2, backup)
            raise DiskError('%s; %s' % (e, msg))
        from .guard import Fingerprint
        st = os.stat(long_path(doc.path))
        doc.buf = new_bytes; doc.fingerprint = Fingerprint(len(new_bytes), st.st_mtime_ns, h)
        if doc.journal: doc.journal.log('save_done', sha256=h)
    return SaveResult(True, doc.path, backup, len(new_bytes), h, rep, time.time() - t0, doc.version)


def restore(path, which=None):
    path = os.path.realpath(path)      # same key as open_doc: backups, lock and journal of the real file
    with Lock(path):                   # a restore is a replace: it must not interleave with a SAVE! of the same file
        return _restore(path, which)
