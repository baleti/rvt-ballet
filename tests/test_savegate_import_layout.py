"""One-repo layout: the savegate project dir sits at the repo root (package in savegate/savegate). With cwd = repo root a bare
'import savegate' binds that dir as an EMPTY namespace package (no Config), and every in-place SAVE! failed with
"module 'savegate' has no attribute 'Config'" (input untouched, but saving was impossible). rvtballet.save._import must return the
real package, also when the namespace module was already imported. Pure import test, no model files."""
import os, sys, subprocess
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
code = r'''
import sys; sys.path.insert(0, '.')
import savegate as early      # what a script run from the repo root gets
from rvtballet import save
A0 = save._cached_adapter()      # first: a direct caller with the namespace module bound and no prior _import()
sg = save._import()
assert sg is not None, 'savegate not importable'
assert getattr(sg, '__file__', None), ('namespace package bound', sg)
assert hasattr(sg, 'Config'), ('no Config on', sg)
A = save._cached_adapter()      # direct callers (tools, tests) without a prior _import()
assert A.__mro__[1].__module__ == 'savegate.adapters', A.__mro__
print('ok', sg.__file__)
'''
r = subprocess.run([sys.executable, '-c', code], cwd=R, capture_output=True, text=True, stdin=subprocess.DEVNULL)
print(r.stdout + r.stderr[-800:])
assert r.returncode == 0 and r.stdout.startswith('ok'), 'savegate import resolves to the wrong module'
print('pass')
