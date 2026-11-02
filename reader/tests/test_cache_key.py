"""Cache key of rvt2text must change when any module next to it changes (mtime), including fmt_parser/rvtfmt/.so. Synthetic: copies the code dir to a temp dir."""
import os, sys, shutil, tempfile, glob, importlib.util
here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
d = tempfile.mkdtemp()
for f in glob.glob(os.path.join(here, '*.py')) + glob.glob(os.path.join(here, '*.so')): shutil.copy2(f, d)
open(os.path.join(d, 'rvt_core_fake.so'), 'wb').write(b'x')
sample = os.path.join(d, 'sample.rvt'); open(sample, 'wb').write(b'x' * 10)
spec = importlib.util.spec_from_file_location('rvt2text_t', os.path.join(d, 'rvt2text.py')); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
base = m._cache_key(sample); assert m._cache_key(sample) == base
bad = []
for name in ('fmt_parser.py', 'rvtfmt.py', 'rvt_decode.py', 'rvt_core_fake.so'):
    p = os.path.join(d, name)
    if not os.path.exists(p): continue
    st = os.stat(p); os.utime(p, (st.st_atime, st.st_mtime + 5))
    k = m._cache_key(sample)
    if k == base: bad.append(name)
    base = k
shutil.rmtree(d)
print('stale-key modules:', bad or 'none'); sys.exit(1 if bad else 0)
