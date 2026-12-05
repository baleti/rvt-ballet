"""Tiny stand-in for pytest, for hosts where pytest cannot be installed (remote-host has no package index).
Runs the pytest-style `def test_*` functions of tests/test_*.py that unittest discovery does not see.
Supports what tests/ uses: skip, skipif, importorskip, raises, parametrize, fixtures tmp_path, tmp_path_factory, monkeypatch, capsys,
and simple (module-scope or function) fixtures defined with @pytest.fixture. Not a pytest replacement: no capfd, no plugins, no -k.
Usage: python3 tools/minipytest.py [tests/test_x.py ...]   (default: every tests/test_*.py without unittest.TestCase)
Exit code 0 if nothing failed (skips are listed)."""
import contextlib, importlib.util, inspect, io, itertools, os, shutil, sys, tempfile, traceback, types
from pathlib import Path


class Skipped(Exception): pass


def _skip(reason=''): raise Skipped(reason)


def _importorskip(name, *a, **k):
    try: return __import__(name)
    except ImportError: raise Skipped('no module ' + name)


class _Raises:
    def __init__(self, exc, match=None): self.exc, self.match, self.value = exc, match, None
    def __enter__(self): return self
    def __exit__(self, t, v, tb):
        if t is None: raise AssertionError('DID NOT RAISE %r' % (self.exc,))
        if not issubclass(t, self.exc): return False
        self.value = v
        if self.match:
            import re
            assert re.search(self.match, str(v)), 'pattern %r not in %r' % (self.match, str(v))
        return True


class _Mark:
    def skipif(self, cond, reason=''):
        def d(f):
            f._skipif = getattr(f, '_skipif', []) + [(cond, reason)]; return f
        d._mark_skip = (cond, reason)
        return d
    def skip(self, reason=''):
        def d(f):
            f._skipif = getattr(f, '_skipif', []) + [(True, reason)]; return f
        return d
    def parametrize(self, names, values):
        names = [n.strip() for n in names.split(',')] if isinstance(names, str) else list(names)
        def d(f):
            f._params = (names, list(values)); return f
        return d


def _fixture(*a, **k):
    if a and callable(a[0]) and not k:
        a[0]._is_fixture = True; return a[0]
    def d(f):
        f._is_fixture = True; return f
    return d


pytest = types.ModuleType('pytest')
pytest.skip, pytest.importorskip, pytest.raises, pytest.mark, pytest.fixture = _skip, _importorskip, _Raises, _Mark(), _fixture
sys.modules.setdefault('pytest', pytest)


class _Monkeypatch:
    def __init__(self): self._undo = []
    def setenv(self, k, v, prepend=None): self._undo.append(('env', k, os.environ.get(k))); os.environ[k] = str(v)
    def delenv(self, k, raising=True):
        if k in os.environ: self._undo.append(('env', k, os.environ[k])); del os.environ[k]
        elif raising: raise KeyError(k)
    def setattr(self, obj, name, value=None, raising=True):
        if isinstance(obj, str): mod, _, attr = obj.rpartition('.'); obj, name, value = importlib.import_module(mod), attr, name
        self._undo.append(('attr', obj, name, getattr(obj, name, None), hasattr(obj, name))); setattr(obj, name, value)
    def chdir(self, p): self._undo.append(('cwd', os.getcwd())); os.chdir(p)
    def setitem(self, d, k, v): self._undo.append(('item', d, k, d.get(k), k in d)); d[k] = v
    def undo(self):
        for u in reversed(self._undo):
            if u[0] == 'env': (os.environ.pop(u[1], None) if u[2] is None else os.environ.__setitem__(u[1], u[2]))
            elif u[0] == 'attr': (setattr(u[1], u[2], u[3]) if u[4] else delattr(u[1], u[2]))
            elif u[0] == 'cwd': os.chdir(u[1])
            elif u[0] == 'item': (u[1].__setitem__(u[2], u[3]) if u[4] else u[1].pop(u[2], None))


class _Capsys:
    def __init__(self): self.out, self.err = io.StringIO(), io.StringIO(); self._o, self._e = sys.stdout, sys.stderr; sys.stdout, sys.stderr = self.out, self.err
    def readouterr(self):
        r = types.SimpleNamespace(out=self.out.getvalue(), err=self.err.getvalue()); self.out.seek(0); self.out.truncate(); self.err.seek(0); self.err.truncate(); return r
    def close(self): sys.stdout, sys.stderr = self._o, self._e


class _Factory:
    def __init__(self, root): self.root, self.n = root, 0
    def mktemp(self, name, numbered=True): self.n += 1; p = Path(self.root) / ('%s%d' % (name, self.n)); p.mkdir(parents=True); return p


def _call(fn, mod, cache, cleanup, extra=None):
    kw = {}
    for name in inspect.signature(fn).parameters:
        if extra and name in extra: kw[name] = extra[name]; continue
        if name == 'tmp_path': d = tempfile.mkdtemp(); cleanup.append(lambda d=d: shutil.rmtree(d, ignore_errors=True)); kw[name] = Path(d)
        elif name == 'tmp_path_factory':
            if 'tpf' not in cache: d = tempfile.mkdtemp(); cache['tpf'] = _Factory(d); cache['_dirs'] = cache.get('_dirs', []) + [d]
            kw[name] = cache['tpf']
        elif name == 'monkeypatch': m = _Monkeypatch(); cleanup.append(m.undo); kw[name] = m
        elif name == 'capsys': c = _Capsys(); cleanup.append(c.close); kw[name] = c
        elif getattr(getattr(mod, name, None), '_is_fixture', False):
            if name not in cache: cache[name] = _call(getattr(mod, name), mod, cache, cleanup)
            kw[name] = cache[name]
        else: raise Skipped('unsupported fixture ' + name)
    return fn(**kw)


def run_file(path):
    spec = importlib.util.spec_from_file_location('mp_' + Path(path).stem, path); mod = importlib.util.module_from_spec(spec)
    res = []
    try: spec.loader.exec_module(mod)
    except Skipped as e: return [(path, 'module', 'skip', str(e))]
    except BaseException as e: return [(path, 'module', 'error', 'import: %s: %s' % (type(e).__name__, e))]
    cache = {}
    for name, fn in sorted(vars(mod).items(), key=lambda kv: getattr(kv[1], '__code__', None) and kv[1].__code__.co_firstlineno or 0):
        if not (name.startswith('test_') and inspect.isfunction(fn)): continue
        cases = [({}, '')]
        if hasattr(fn, '_params'):
            names, vals = fn._params; cases = [(dict(zip(names, v if len(names) > 1 else (v,))), '[%s]' % i) for i, v in enumerate(vals)]
        for extra, tag in cases:
            cleanup = []
            try:
                pm = getattr(mod, 'pytestmark', None)
                for m in (pm if isinstance(pm, list) else [pm] if pm else []):
                    c = getattr(m, '_mark_skip', None)
                    if c and c[0]: raise Skipped(c[1])
                for cond, why in getattr(fn, '_skipif', []):
                    if cond: raise Skipped(why)
                _call(fn, mod, cache, cleanup, extra); res.append((path, name + tag, 'pass', ''))
            except Skipped as e: res.append((path, name + tag, 'skip', str(e)))
            except BaseException as e: res.append((path, name + tag, 'FAIL', ''.join(traceback.format_exception_only(type(e), e)).strip()[:300]))
            finally:
                for c in reversed(cleanup):
                    with contextlib.suppress(Exception): c()
    for d in cache.get('_dirs', []): shutil.rmtree(d, ignore_errors=True)
    return res


def main(argv):
    root = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(root)); os.chdir(root)
    files = argv or sorted(str(p) for p in (root / 'tests').glob('test_*.py') if 'unittest.TestCase' not in p.read_text(encoding='utf-8'))
    tally = {'pass': 0, 'skip': 0, 'FAIL': 0, 'error': 0}; bad = []
    for f in files:
        for path, name, st, msg in run_file(f):
            tally[st] += 1
            if st in ('FAIL', 'error'): bad.append((path, name, msg))
            if st == 'skip': print('SKIP %s::%s %s' % (os.path.basename(path), name, msg[:70]))
    for b in bad: print('FAIL %s::%s %s' % (os.path.basename(b[0]), b[1], b[2]))
    print('minipytest: %s' % ', '.join('%d %s' % (v, k) for k, v in tally.items()))
    return 1 if bad else 0


if __name__ == '__main__': sys.exit(main(sys.argv[1:]))
