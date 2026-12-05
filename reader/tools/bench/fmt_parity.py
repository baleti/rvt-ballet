"""fmt_parser._parse_raw vs rvt_core.parse_formats over the Formats/Latest stream of every corpus file (dedup by content). Usage: fmt_parity.py NATIVE_DIR"""
import sys, glob, os, time, hashlib
sys.path.insert(0, sys.argv[1]); sys.path.insert(1, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
import rvt_core, olefile, fmt_parser as fp
from rvtfmt import inflate_stream
seen = {}; tp = tn = 0.0
for f in sorted(glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'corpus', '*', '*.rvt'))):
    try:
        o = olefile.OleFileIO(f); pre, fm, _ = inflate_stream(o.openstream('Formats/Latest').read())
    except Exception as e:
        continue
    k = hashlib.sha1(fm).hexdigest()
    if k in seen: continue
    t = time.time(); a = fp._parse_raw(fm); tp += time.time() - t
    t = time.time(); b = rvt_core.parse_formats(bytes(fm)); tn += time.time() - t
    seen[k] = a == (b[0], b[1]) if b else False
print('distinct schemas', len(seen), 'equal', sum(seen.values()), 'python %.2fs native %.3fs' % (tp, tn))
