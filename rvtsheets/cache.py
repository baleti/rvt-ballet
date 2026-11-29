"""Persistent artefact cache: ~/.cache/rvt-sheets/<key>/ with
  doc.json            sheet/view summary (+ which artefacts exist)
  sheet_<id>.svg      full sheets           view_<id>.svg   views
  thumb_<kind>_<id>.png  320 px thumbnails  meta.json       file, key parts, timings
key = sha1(file content sha1 | rvtsheets drawing-code version | SETTINGS_VERSION | installed font files | RVT_* drawing switches if any set): any change of the file or of this package's drawing code
gives a new directory (old ones can be deleted freely; warm prunes them). The reader version (~/rvt-research rvt*.py, g103_get.py, json
tables) is recorded in meta.json but is NOT part of the key: the reader is edited many times a day by another session and a demo cache must
survive that; `rvt-sheets warm --refresh` redraws with the current reader.
~/.cache/rvt-sheets/READY.json lists prepared files (warm)."""
import os, sys, json, glob, hashlib, time, subprocess, shutil

ROOT = os.environ.get('RVT_SHEETS_CACHE', os.path.expanduser('~/.cache/rvt-sheets'))
HERE = os.path.dirname(os.path.abspath(__file__))
READER_DIR = os.environ.get('RVT_READER_DIR', os.path.expanduser('~/rvt-research'))
SETTINGS_VERSION = '1'          # bump when output-affecting settings change (pixel sizes, tolerances...)


def _hash_files(files):
    h = hashlib.sha1()
    for f in sorted(files):
        try: h.update(os.path.basename(f).encode()); h.update(open(f, 'rb').read())
        except OSError: pass
    return h.hexdigest()[:12]


NOT_DRAWING = {'server.py', 'warm.py', 'cache.py', 'cachereport.py', 'drawings.py', 'pdf.py', '__init__.py'}     # serving code: changing it keeps the cache


def code_version():
    return _hash_files([f for f in glob.glob(os.path.join(HERE, '*.py')) + glob.glob(os.path.join(HERE, 'vg', '*.py')) if os.path.basename(f) not in NOT_DRAWING]
                       + glob.glob(os.path.join(HERE, 'data', '*.json')))


def reader_version():
    return _hash_files(glob.glob(os.path.join(READER_DIR, 'rvt*.py')) + glob.glob(os.path.join(READER_DIR, 'g103_get.py'))
                       + glob.glob(os.path.join(READER_DIR, '*_names.json')))


FONT_NAMES = ('Arial', 'Arial Black', 'Trebuchet MS', 'Georgia', 'Verdana', 'Times New Roman', 'Tahoma', 'Calibri', 'Segoe UI')
_FONT_VER = None


def font_version():
    """which font files the common Revit fonts resolve to on this machine (regular and bold): text widths drive wrapping, leaders and tag
    layout, so a cache drawn with fallback fonts must not be reused once the real fonts are installed (remote-host without Trebuchet MS: Snowdon
    Structural S000 words 142 vs 299 of 390 matching Revit's PDF). Memoised per process; RVT_CACHE_FONTKEY=0 leaves fonts out of the key."""
    global _FONT_VER
    if _FONT_VER is None:
        h = hashlib.sha1()
        for name in FONT_NAMES:
            for bold in (False, True):
                path = ''
                try:
                    if shutil.which('fc-match'):
                        path = subprocess.run(['fc-match', '-f', '%{file}', '%s:%s' % (name, 'bold' if bold else 'regular')], capture_output=True, text=True, timeout=5).stdout
                    else:
                        from . import _plat; path = _plat.fonts().find(name, bold)[0] or ''
                except Exception: path = ''
                try: sz = os.path.getsize(path)
                except OSError: sz = 0
                h.update(('%s|%d|%s|%d;' % (name, bold, os.path.basename(path), sz)).encode())
        _FONT_VER = h.hexdigest()[:12]
    return _FONT_VER


ENV_NOT_DRAWING = {'RVT_SHEETS_CACHE', 'RVT_BROWSER', 'RVT_READER_DIR', 'RVT_CACHE_FONTKEY', 'RVT_DEBUG'}      # RVT_SHADE_DEBUG changes the drawing (flat / camnormal / id): keyed


def env_switches():
    """the RVT_* environment switches that can change a drawing (RVT_PIPE_SINGLELINE_NOCUT=0, RVT_TOPO_OUTLINE=0...): part of the key when
    any is set, so an A/B measurement with a switch off does not reuse the drawings made with it on. RVT_CACHE_ENVKEY=0 leaves them out."""
    if os.environ.get('RVT_CACHE_ENVKEY', '1') != '1': return {}
    return {k: v for k, v in sorted(os.environ.items()) if k.startswith('RVT_') and k not in ENV_NOT_DRAWING and k != 'RVT_CACHE_ENVKEY'}


def file_hash(path):
    """content sha1, memoised per (path, size, mtime) in ROOT/filehash.json"""
    os.makedirs(ROOT, exist_ok=True)
    idx_fn = os.path.join(ROOT, 'filehash.json')
    try: idx = json.load(open(idx_fn, encoding='utf-8'))
    except Exception: idx = {}
    st = os.stat(path); k = '%s|%d|%d' % (os.path.normcase(os.path.abspath(path)), st.st_size, int(st.st_mtime))      # normcase: C:\Users and c:\users are one file on Windows
    if k in idx: return idx[k]
    h = hashlib.sha1()
    with open(path, 'rb') as fh:
        for b in iter(lambda: fh.read(1 << 22), b''): h.update(b)
    idx[k] = h.hexdigest()
    tmp = idx_fn + '.%d' % os.getpid(); json.dump(idx, open(tmp, 'w', encoding='utf-8')); replace_retry(tmp, idx_fn)
    return idx[k]


def replace_retry(src, dst, tries=12):
    """os.replace; on Windows retry with backoff while antivirus/indexer/another process holds dst (PermissionError)"""
    d = 0.02
    for i in range(tries):
        try: return os.replace(src, dst)
        except PermissionError:
            if i == tries - 1 or sys.platform != 'win32': raise
            time.sleep(d); d = min(d * 2, 0.5)


class Cache:
    def __init__(self, path, key=None):
        """key: reuse a known cache directory (warm workers keep their parent's key even if the code changes meanwhile)"""
        self.path = os.path.abspath(path)
        self.parts = {'file': file_hash(self.path), 'code': code_version(), 'settings': SETTINGS_VERSION}
        if os.environ.get('RVT_CACHE_FONTKEY', '1') == '1': self.parts['fonts'] = font_version()
        sw = env_switches()
        if sw: self.parts['env'] = sw           # only when a drawing switch is set: the default key (no switches) is unchanged
        self.key = key or hashlib.sha1(json.dumps(self.parts, sort_keys=True).encode()).hexdigest()[:16]
        self.parts['reader'] = reader_version()
        self.dir = os.path.join(ROOT, self.key); os.makedirs(self.dir, exist_ok=True)
        if not self.has('meta.json'): self.write('meta.json', json.dumps({'path': self.path, 'parts': self.parts, 'created': time.strftime('%Y-%m-%d %H:%M:%S')}))

    def fn(self, name): return os.path.join(self.dir, name)
    def has(self, name): return os.path.exists(self.fn(name))
    def read(self, name, mode='r'):
        with open(self.fn(name), mode, **({} if 'b' in mode else {'encoding': 'utf-8', 'newline': ''})) as fh: return fh.read()

    def write(self, name, data):
        tmp = self.fn(name) + '.%d.tmp' % os.getpid()
        with open(tmp, 'wb') if isinstance(data, bytes) else open(tmp, 'w', encoding='utf-8', newline='') as fh: fh.write(data)
        replace_retry(tmp, self.fn(name))

    def doc(self):
        try: return json.loads(self.read('doc.json'))
        except Exception: return None

    def thumb(self, kind, eid, width=320):
        """PNG thumbnail of a cached SVG (rsvg-convert); None when unavailable"""
        src = self.fn('%s_%d.svg' % (kind, eid)); dst = 'thumb_%s_%d.png' % (kind, eid)
        if self.has(dst): return self.fn(dst)
        if not os.path.exists(src): return None
        if not shutil.which('rsvg-convert'):                       # Windows / macOS: headless Edge/Chrome (rvtplat.render)
            try:
                from . import _plat; _plat.render().svg_to_png(src, self.fn(dst) + '.tmp.png', width=width)
                replace_retry(self.fn(dst) + '.tmp.png', self.fn(dst)); return self.fn(dst)
            except Exception: return None
        try:
            subprocess.run(['rsvg-convert', '-w', str(width), '-b', 'white', src, '-o', self.fn(dst) + '.tmp'], check=True, timeout=120, capture_output=True)
            replace_retry(self.fn(dst) + '.tmp', self.fn(dst)); return self.fn(dst)
        except Exception: return None


def best_complete(path, file_sha=None):
    """newest COMPLETE cache directory of this file content (any drawing-code / reader version): key or None. Complete = warm finished
    (complete.json) or, for caches warmed before that marker existed, READY.json lists the key with no failed drawing. Lets the server open
    at once after a code or reader change instead of rendering on the demo machine (c2-viewer request, HOOKS.md 2026-10-15)."""
    path = os.path.abspath(path); sha = file_sha or file_hash(path)
    try: ready = json.load(open(os.path.join(ROOT, 'READY.json'), encoding='utf-8')).get(path) or {}
    except Exception: ready = {}
    best = None
    for d in os.listdir(ROOT) if os.path.isdir(ROOT) else []:
        p = os.path.join(ROOT, d)
        try: meta = json.load(open(os.path.join(p, 'meta.json'), encoding='utf-8'))
        except Exception: continue
        if meta.get('path') != path or (meta.get('parts') or {}).get('file') != sha or not os.path.exists(os.path.join(p, 'doc.json')): continue
        c = os.path.join(p, 'complete.json')
        if os.path.exists(c): t = os.path.getmtime(c)
        elif ready.get('key') == d and not ready.get('failed'): t = os.path.getmtime(os.path.join(p, 'doc.json'))
        else: continue
        if best is None or t > best[0]: best = (t, d)
    return best[1] if best else None


def mark_ready(cache, summary, seconds, port=8810, failed=0):
    cache.write('complete.json', json.dumps({'failed': failed, 'prepared': time.strftime('%Y-%m-%d %H:%M:%S'), 'parts': cache.parts}))
    fn = os.path.join(ROOT, 'READY.json')
    try: ready = json.load(open(fn, encoding='utf-8'))
    except Exception: ready = {}
    ready[cache.path] = {'key': cache.key, 'parts': cache.parts, 'sheets': len(summary['sheets']), 'views': len(summary['views']),
                         'failed': failed, 'warm_seconds': round(seconds, 1), 'prepared': time.strftime('%Y-%m-%d %H:%M:%S'),
                         'demo': '%s %s --sheets' % (os.path.expanduser('~/src/rvt-viewer/bin/rvt-view'), cache.path),
                         'standalone': '%s serve %s --port %d' % (os.path.join(os.path.dirname(HERE), 'rvt-sheets'), cache.path, port)}
    tmp = fn + '.%d' % os.getpid(); json.dump(ready, open(tmp, 'w', encoding='utf-8'), indent=1); replace_retry(tmp, fn)
