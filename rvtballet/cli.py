"""rvt-ballet FILE.rvt [FILE2.rvt ...] | open FILES | convert FILE.rvt OUTDIR | serve [DIRS...] | info FILE | edit FILE OPS... -o OUT"""
import urllib.parse, os, sys, argparse, hashlib, json, subprocess, shutil, time
from . import reader, plat

def model_dir(path):
    key = hashlib.md5(('%s|%s|%s|%s' % (os.path.abspath(path), os.path.getmtime(path), os.path.getsize(path), reader.reader_stamp() + reader.viewer_stamp())).encode()).hexdigest()[:12]
    return os.path.join(reader.CACHE_DIR, 'models', os.path.splitext(os.path.basename(path))[0] + '-' + key)

BUILD_VERSION = 'b3'

def check_input(path):
    """-> None when `path` looks like a readable Revit file, else a one-line human reason (no traceback in a demo)"""
    if not os.path.exists(path): return 'file not found: %s' % path
    if os.path.isdir(path): return 'this is a folder, not a .rvt/.rte/.rfa file: %s' % path
    import stat
    if not stat.S_ISREG(os.stat(path).st_mode): return 'not a regular file (pipe, device or socket): %s' % path      # c6x-rvtwrite: open() on a FIFO blocks forever
    try:
        with open(path, 'rb') as f: head = f.read(8)
    except OSError as ex: return 'cannot read %s: %s' % (path, ex.strerror)
    if os.path.getsize(path) == 0: return '%s is empty (0 bytes)' % os.path.basename(path)
    if head != b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1': return '%s is not a Revit file (no OLE2 header; Revit .rvt/.rte/.rfa files start with D0CF11E0A1B11AE1)' % os.path.basename(path)
    return None

def friendly_error(ex):
    """short, specific reason for a failed conversion"""
    t = '%s: %s' % (type(ex).__name__, ex)
    if 'gzip' in t or 'zlib' in t or 'Incorrect header' in t or 'truncated' in t.lower(): return 'the file looks truncated or corrupted (%s)' % t[:120]
    if 'NotOleFile' in t: return 'not a Revit file (%s)' % t[:120]
    if isinstance(ex, MemoryError): return 'out of memory while reading this file'
    return t[:200]

def best_cached(path):
    """newest COMPLETE conversion of this very file (same path, size, mtime) made with any reader/viewer version, or None. A reader or converter change must never
    turn a prepared demo into a cold conversion: the older complete model opens at once and the page offers the update."""
    root = os.path.join(reader.CACHE_DIR, 'models'); ap = os.path.abspath(path); base = os.path.splitext(os.path.basename(path))[0] + '-'
    try: sz = os.path.getsize(path); mt = os.path.getmtime(path)
    except OSError: return None
    best = None
    for n in os.listdir(root) if os.path.isdir(root) else []:
        if not n.startswith(base) or n.endswith('.tmp'): continue
        d = os.path.join(root, n)
        try:
            sm = json.load(open(os.path.join(d, 'summary.json')))
            if sm.get('src') != ap or sm.get('size') != sz or (sm.get('mtime') is not None and abs(sm['mtime'] - mt) > 1e-3): continue
            if json.load(open(os.path.join(d, 'meta.json'))).get('phase') != 'done': continue
            if best is None or (sm.get('built') or 0) > best[0]: best = (sm.get('built') or 0, d)
        except Exception: continue
    return best[1] if best else None

def ensure(path, force=False, log=print):
    from . import build
    d = model_dir(path)
    if force or not os.path.exists(os.path.join(d, 'meta.json')):
        tmp = d + '.tmp'; shutil.rmtree(tmp, ignore_errors=True)
        build.convert(path, tmp, log); shutil.rmtree(d, ignore_errors=True); os.rename(tmp, d)
    else: log('cache hit: %s' % d)
    return d

def hypr_env():
    env = dict(os.environ)
    if not env.get('HYPRLAND_INSTANCE_SIGNATURE'):
        d = os.path.join(env.get('XDG_RUNTIME_DIR', '/run/user/%d' % os.getuid()), 'hypr')
        try:
            c = sorted((os.path.getmtime(os.path.join(d, x)), x) for x in os.listdir(d) if os.path.exists(os.path.join(d, x, '.socket.sock')))
            if c: env['HYPRLAND_INSTANCE_SIGNATURE'] = c[-1][1]
        except OSError: pass
    return env

def open_browser(url, workspace=None, headless=False):
    prof = os.path.join(reader.CACHE_DIR, 'chromium-profile')
    extra = ['--enable-unsafe-webgpu', '--ignore-gpu-blocklist']
    if os.environ.get('RVT_BALLET_CDP'): extra.append('--remote-debugging-port=' + os.environ['RVT_BALLET_CDP'])
    if workspace and sys.platform.startswith('linux') and shutil.which('hyprctl'):       # Hyprland placement only where it exists
        import shlex
        cmd = plat.browser.app_command(url, prof, extra=extra) or ['chromium', '--app=' + url, '--user-data-dir=' + prof] + extra
        code = 'hl.dispatch(hl.dsp.exec_cmd(%s))' % json.dumps('[workspace %s silent] %s' % (workspace, ' '.join(shlex.quote(c) for c in cmd)))
        subprocess.run(['hyprctl', 'eval', code], env=hypr_env())
    else: plat.browser.open_app(url, prof, extra=extra)

def stale_mark(d):
    try:
        st = json.load(open(os.path.join(d, 'meta.json'))).get('stamps') or {}
        return '' if st.get('reader') == reader.reader_stamp() and st.get('viewer') == reader.viewer_stamp() else ' (stale: reader/viewer changed, reopen the .rvt to reconvert)'
    except Exception: return ''

def dir_size(d):
    return sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(d) for f in fs)

def prepare(files):
    """--prepare: fully convert + cache each model (Rust fast path, own capped process), ask the sheets session to pre-render all sheets/views (`rvt-sheets warm FILE`, see ~/src/rvt-sheets/HOOKS.md),
    then print READY with the exact demo command and what is cached"""
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sheets_cli = os.path.join(plat.paths.sheets_dir(here) or os.path.expanduser('~/src/rvt-sheets'), 'rvt-sheets'); summary = []
    for f in files:
        f = os.path.abspath(f)
        if not os.path.isfile(f): print('not a file: ' + f); continue
        d = model_dir(f); t = time.time(); line = {'file': f}
        done = os.path.exists(os.path.join(d, 'meta.json')) and json.load(open(os.path.join(d, 'meta.json'))).get('phase') == 'done'
        if done: print('[model] %s: already cached (%s)' % (os.path.basename(f), d)); line['model'] = 'cached'
        else:
            print('[model] converting %s (progress: see the banner when opened; this runs the capped converter) ...' % os.path.basename(f), flush=True)
            r = subprocess.run([os.path.join(here, 'rvt-ballet'), 'convert', f, d], env=dict(os.environ, RVT_MAT_PY_MB=os.environ.get('RVT_MAT_PY_MB', '60')))      # offline prep: per-face materials (Python meshes) up to 60 MB
            if r.returncode != 0: print('[model] conversion FAILED (exit %d)' % r.returncode); line['model'] = 'FAILED'; summary.append(line); continue
            line['model'] = 'converted in %.0f s' % (time.time() - t)
        sm = {}
        try: sm = json.load(open(os.path.join(d, 'summary.json')))
        except Exception: pass
        line['dir'] = d; line['size_mb'] = round(dir_size(d) / 1e6, 1); line['elements'] = sm.get('elements')
        # sheets warm (owned by rvt-sheets; do not duplicate its caching)
        t = time.time()
        if os.path.exists(sheets_cli):
            big = os.path.getsize(f) > float(os.environ.get('RVT_WARM_remote-host_MB', '15')) * 1e6 and os.path.exists(os.path.expanduser('~/.local/share/offload/h1run'))
            r = subprocess.run([sheets_cli, 'warm', f] + (['--remote-host'] if big else []), capture_output=True, text=True); out = (r.stdout or '') + (r.stderr or '')
            if big and r.returncode != 0 and 'warmed' not in out and os.environ.get('RVT_WARM_NO_LOCAL'): print('[sheets] remote-host warm failed, local warm disabled (RVT_WARM_NO_LOCAL)')
            elif big and r.returncode != 0 and 'warmed' not in out:       # remote-host busy/unreachable: warm here, niced
                print('[sheets] remote-host warm failed (%s): warming locally' % out.strip()[-160:]); r = subprocess.run(['nice', '-n', '15', sheets_cli, 'warm', f], capture_output=True, text=True); out = (r.stdout or '') + (r.stderr or '')
            if r.returncode == 0: line['sheets'] = 'warmed in %.0f s' % (time.time() - t); print('[sheets] warm ok:\n' + out.strip()[-600:])
            elif 'invalid choice' in out or 'usage' in out.lower() or 'unknown' in out.lower(): line['sheets'] = 'NOT warmed: rvt-sheets has no `warm` command yet (sheets render on first open)'; print('[sheets] ' + line['sheets'])
            else: line['sheets'] = 'warm failed (exit %d)' % r.returncode; print('[sheets] ' + line['sheets'] + '\n' + out.strip()[-400:])
        else: line['sheets'] = 'rvt-sheets not installed'; print('[sheets] not installed (%s)' % sheets_cli)
        summary.append(line)
    sc = plat.dirs.cache_dir('rvt-sheets'); nsc = len(os.listdir(sc)) if os.path.isdir(sc) else 0
    print('\nCached:')
    for l in summary: print('  %s: model %s (%s MB, %s elements) | sheets: %s' % (os.path.basename(l['file']), l.get('model'), l.get('size_mb'), l.get('elements'), l.get('sheets')))
    print('  sheets cache directory %s: %d entries' % (sc, nsc))
    for l in summary:
        if l.get('model') != 'FAILED': print('\nREADY: %s %s --sheets' % (os.path.join(here, 'bin', 'rvt-ballet'), l['file']))

QUERY = ('sheets', 'sheet-sets', 'views', 'levels', 'grids', 'counts', 'elements', 'collect', 'walls-red-material', 'walls', 'wall-types', 'floors', 'floor-types', 'roofs',
         'ceilings', 'stairs', 'railings', 'rooms', 'doors', 'windows', 'furniture', 'generic-models', 'columns', 'framing', 'family-instances', 'types',
         'families', 'materials', 'revisions', 'schedules', 'links', 'text-notes', 'dimensions', 'curtain-panels')       # == fastquery commands (tests/test_query_cli.py checks)
SUBCOMMANDS = ('open', 'convert', 'serve', 'info', 'edit', 'doctor', 'query', 'diff', 'check', 'install-skill') + QUERY
HELP = """rvt-ballet: read, query, view and (preliminarily) edit Revit .rvt files.

query (cold, read-only, no conversion, about 2-4 s on a 1 GB model; `rvt-ballet query --help` for every command and option):
  rvt-ballet sheets FILE.rvt                 sheets: number, title, issue date, revisions, placed views
  rvt-ballet sheet-sets FILE                 saved sheet sets with their member sheet numbers
  rvt-ballet views | levels | grids FILE     views by class, levels with elevation, grid names
  rvt-ballet counts FILE [--json]            element counts by category and class
  rvt-ballet elements FILE [--tsv]           one row per element: id, class, category, owner view, family, bbox
  rvt-ballet walls | doors | rooms | ... FILE  ready element lists (see query --help); --json / --tsv / --fields / --where
  rvt-ballet query collect FILE --class Wall | --category Doors   general collector (FilteredElementCollector-like)
  rvt-ballet query walls-red-material FILE   benchmark compound query
  (`rvt-ballet query CMD FILE` and `rvt-ballet CMD FILE` are the same)
file:
  rvt-ballet info FILE [--save]              version, worksharing, project information, editors (header only, about 1 s)
  rvt-ballet check FILE                      integrity check (page ECC, gzip checksums)
  rvt-ballet diff A.rvt B.rvt [--deep IDS]   before/after comparison at element-header level
edit and view:
  rvt-ballet edit FILE OPS -o OUT | --list-ops
  rvt-ballet FILE.rvt [--sheets] | open | convert | serve | doctor
agents:
  rvt-ballet install-skill                   install the Claude skill (rvt-query) into every ~/.claude* config dir; docs/agent-queries.md
"""
BIG_MB = float(os.environ.get('RVT_BIG_MB', '300'))


def normalize_argv(argv):
    """`rvt-ballet A.rvt B.rvt --sheets` is `rvt-ballet open A.rvt B.rvt --sheets`: anything that is not a subcommand (or -h/--help) opens"""
    argv = list(argv)
    if argv and argv[0] not in SUBCOMMANDS and argv[0] not in ('-h', '--help', 'help'): argv = ['open'] + argv
    return argv


def main(argv=None):
    try:
        from . import stable; stable.install_term_cleanup()
    except Exception: pass
    argv = normalize_argv(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == 'info' and '--save' in argv:        # the save-gate report (opens the model through the server code)
        from . import editcli
        from . import stable      # read-only report: guarded against a save under way (edit is not wrapped: it writes files, the gate has its own checks)
        sys.exit(stable.run([x for x in argv[1:] if x != '--save'], editcli.info_main, print))
    if not argv or argv[0] in ('-h', '--help', 'help'): print(HELP); sys.exit(0)
    if argv[0] == 'query':
        argv = argv[1:]
        if not argv or argv[0] in ('-h', '--help'): argv = ['--help']
    if argv and argv[0] == 'install-skill':
        from . import skill
        sys.exit(skill.main(argv[1:]))
    if argv and (argv[0] in QUERY or argv[0] == '--help') and not (argv[0] == 'counts' and '--by' in argv):      # cold read-only queries (fastquery), never the geometry pipeline
        from . import fastquery
        sys.exit(fastquery.main(argv))
    if argv and argv[0] in ('info', 'counts', 'diff', 'check'):       # file information, counts --by, before/after diff, integrity check
        from . import infocli
        sys.exit(infocli.main(argv))
    if argv and argv[0] == 'doctor':
        from . import doctor
        sys.exit(doctor.main(argv[1:]))
    if argv and argv[0] == 'edit':
        from . import editcli
        def _say(*a):      # a dead stdout (closed pipe, /dev/full) must not turn a completed save into a failure or abort the run half way
            try: print(*[x.encode('utf-8', 'backslashreplace').decode('utf-8') if isinstance(x, str) else x for x in a], flush=True)      # flush now: a buffered line only fails at a LATER flush (multiprocessing flushes before each fork); lone surrogates echoed from user input are escaped, not fatal
            except OSError:      # the failed bytes stay in sys.stdout's buffer and every later flush raises again: multiprocessing flushes before each fork, so the in-place family census (fastquery workers) failed and the edit was REFUSED (c5x-opusupgrade 82); point stdout at /dev/null for the rest of the run
                try:
                    dn = os.open(os.devnull, os.O_WRONLY); os.dup2(dn, 1); os.close(dn)
                    sys.stdout = open(os.devnull, 'w')
                except OSError: pass
        rc = editcli.edit_main(argv[1:], say=_say)
        try:
            for _s in (sys.stdout, sys.stderr):
                if _s is not None: _s.flush()      # None when the fd was closed at start (`>&-`): the completed save crashed here with AttributeError, rc 1 (c5x-opusupgrade 83)
        except OSError:
            try: dn = os.open(os.devnull, os.O_WRONLY); os.dup2(dn, 1); os.dup2(dn, 2)
            except OSError: pass
        sys.exit(rc)
    ap = argparse.ArgumentParser(prog='rvt-ballet'); sub = ap.add_subparsers(dest='cmd', required=True)
    o = sub.add_parser('open'); o.add_argument('files', nargs='+'); o.add_argument('--port', type=int, default=0); o.add_argument('--no-browser', action='store_true'); o.add_argument('--workspace'); o.add_argument('--rebuild', action='store_true'); o.add_argument('--force', action='store_true', help='open/convert files above %d MB anyway (RVT_BIG_MB)' % BIG_MB); o.add_argument('--sheets', action='store_true', help='open directly on the sheets page'); o.add_argument('--hide', default='', help='comma list of categories hidden at start, e.g. Planting,Entourage (URL ?hide=...)'); o.add_argument('--prepare', action='store_true', help='demo prep: convert + cache the model(s), warm the sheets cache, print the exact demo command, do not serve')
    c = sub.add_parser('convert'); c.add_argument('file'); c.add_argument('out', nargs='?'); c.add_argument('--force', action='store_true', help='convert files above %d MB anyway (RVT_BIG_MB)' % BIG_MB)
    s = sub.add_parser('serve'); s.add_argument('dirs', nargs='*'); s.add_argument('--port', type=int, default=0)
    a = ap.parse_args(argv)
    from . import server
    if a.cmd in ('open', 'convert'):
        bad = [(f, check_input(f)) for f in (a.files if a.cmd == 'open' else [a.file])]
        bad = [(f, m) for f, m in bad if m]
        if bad:
            for f, m in bad: print('rvt-ballet: ' + m, file=sys.stderr)
            if a.cmd == 'convert' or len(bad) == len(a.files): sys.exit(2)
            a.files = [f for f in a.files if f not in {b[0] for b in bad}]
    if a.cmd in ('open', 'convert') and not a.force and not os.environ.get('RVT_FORCE_BIG'):
        big = [f for f in (a.files if a.cmd == 'open' else [a.file]) if os.path.exists(f) and os.path.getsize(f) > BIG_MB * 1e6]
        if big:
            for f in big: print('rvt-ballet: %s is %.0f MB (> %.0f MB): geometry conversion needs many GB of RAM and can run for hours. Use `rvt-ballet info|sheets|views|levels|grids|counts|elements|walls|... FILE` (cold queries, no conversion; rvt-ballet --help), or add --force.' % (os.path.basename(f), os.path.getsize(f) / 1e6, BIG_MB), file=sys.stderr)
            if a.cmd == 'convert' or len(big) == len(a.files): sys.exit(3)
            a.files = [f for f in a.files if f not in big]
    if a.cmd == 'open' and a.prepare: return prepare(a.files)
    if a.cmd == 'convert':
        if not os.environ.get('RVT_CAPPED') and not os.environ.get('RVT_NO_CAP'):
            # every conversion runs under a memory cap + low priority (the reader can balloon on big files); Job Object on Windows, systemd-run on Linux
            env = dict(os.environ, RVT_CAPPED='1')
            gb = float(os.environ.get('RVT_MEM_CAP', '6G').rstrip('GgMm') or 6) / (1024 if os.environ.get('RVT_MEM_CAP', '6G')[-1:] in 'Mm' else 1)
            p = plat.proc.popen_capped([sys.executable, '-c', "import sys; sys.path.insert(0,%r); from rvtballet.cli import main; main(sys.argv[1:])" % os.path.dirname(os.path.dirname(os.path.abspath(__file__)))] + (list(argv) if argv is not None else sys.argv[1:]), mem_gb=gb, env=env)
            sys.exit(p.wait())
        from . import build
        out = a.out or model_dir(a.file)
        try: build.convert(a.file, out)
        except Exception as ex:
            msg = friendly_error(ex); print('rvt-ballet: cannot convert %s: %s' % (os.path.basename(a.file), msg), file=sys.stderr)
            try: json.dump({'stage': 'error', 'msg': 'Cannot open this file: ' + msg, 'pct': 0, 'stages': []}, open(os.path.join(out, 'progress.json'), 'w'))
            except OSError: pass
            sys.exit(1)
        print(out); return
    models = server.Models()
    import threading

    def start_job(f, rebuild=False):
        """convert f in a separate process (UI polls progress.json); on success the finished directory replaces the building one"""
        d = model_dir(f); tmp = d + '.tmp'; mid = os.path.basename(d)
        shutil.rmtree(tmp, ignore_errors=True); os.makedirs(tmp)
        models.add(mid, tmp, os.path.basename(f), building=True); models.m[mid]['src'] = f
        def job():
            p = subprocess.Popen([sys.executable, '-c', "import sys; sys.path.insert(0,%r); from rvtballet.cli import main; main(['convert', %r, %r])" % (os.path.dirname(os.path.dirname(os.path.abspath(__file__))), f, tmp)], stdout=sys.stdout, stderr=sys.stderr)
            if p.wait() == 0 and os.path.exists(os.path.join(tmp, 'meta.json')):
                shutil.rmtree(d, ignore_errors=True); os.rename(tmp, d); models.m[mid]['dir'] = d; models.m[mid]['building'] = False; models.m[mid]['db'] = None
            else:
                try:
                    pj = os.path.join(tmp, 'progress.json'); cur = json.load(open(pj)) if os.path.exists(pj) else {}
                    if cur.get('stage') != 'error': open(pj, 'w').write(json.dumps({'stage': 'error', 'msg': 'conversion failed - see the terminal output', 'pct': 0, 'stages': []}))
                except OSError: pass
        threading.Thread(target=job, daemon=True).start(); return mid
    def open_path(f, fresh=False):
        try: __import__('rvtballet.recent', fromlist=['x']).add(f)      # Open Recent list
        except Exception: pass
        d = model_dir(f); mid = os.path.basename(d)
        if os.path.exists(os.path.join(d, 'meta.json')) and json.load(open(os.path.join(d, 'meta.json'))).get('phase') == 'done':
            models.add(mid, d, os.path.basename(f)); models.m[mid]['src'] = f; return mid
        old = None if fresh or os.environ.get('RVT_FRESH') else best_cached(f)
        if old:                                                          # an older complete conversion: open it now, the page offers the update (never a cold conversion in a demo)
            print('cache hit (older reader/converter version, update offered in the page): %s' % old); mid = os.path.basename(old)
            models.add(mid, old, os.path.basename(f)); models.m[mid]['src'] = f; return mid
        return start_job(f)
    models.open_path = open_path
    models.reconvert = lambda mid: start_job(models.m[mid]['src']) if models.m.get(mid, {}).get('src') else None
    if a.cmd == 'open':
        for f in a.files:
            if a.rebuild: start_job(f)
            else: open_path(f)
    else:
        for d in a.dirs: models.add(os.path.basename(d.rstrip('/')), d, os.path.basename(d.rstrip('/')))
        root = os.path.join(reader.CACHE_DIR, 'models')
        if not a.dirs and os.path.isdir(root):
            for n in sorted(os.listdir(root)):
                if os.path.exists(os.path.join(root, n, 'meta.json')): models.add(n, os.path.join(root, n), n.rsplit('-', 1)[0] + stale_mark(os.path.join(root, n)))
    def ready(port):
        first = next(iter(models.m)) if models.m else ''
        qs = '&'.join(x for x in ['sheets=1' if getattr(a, 'sheets', False) else '', 'hide=' + urllib.parse.quote(a.hide) if getattr(a, 'hide', '') else ''] if x)
        url = 'http://127.0.0.1:%d/%s#%s' % (port, '?' + qs if qs else '', first)
        print('serving', url, flush=True)
        if a.cmd == 'open' and not a.no_browser:
            open_browser(url, a.workspace)
            try: __import__('rvtballet.winplace', fromlist=['x']).start()     # remembers popped-out panel windows (Hyprland)
            except Exception: pass
    server.serve(models, port=a.port, ready=ready)

if __name__ == '__main__': main()
