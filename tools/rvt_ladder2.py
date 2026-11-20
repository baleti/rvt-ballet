#!/usr/bin/env python3
"""rvt_ladder2.py SRC.rvt OUTDIR: mutation-ladder rungs that patch one OLE stream in place with olefile (same length, so the container layout is unchanged).
L8a rewrite Global/ElemTable with identical bytes (container rewrite control); L8b flip the last byte of Global/ElemTable; L7b flip one byte in the middle of Global/Latest.
Negative controls for 'which stream does Revit validate'. Autodesk samples / synthetic only. Prints name<TAB>path<TAB>sha8."""
import sys, os, shutil, hashlib, olefile
src, od = sys.argv[1], sys.argv[2]; os.makedirs(od, exist_ok=True)
def sha8(p): return hashlib.sha256(open(p, 'rb').read()).hexdigest()[:8]
def rung(name, stream, fn):
    d = os.path.join(od, name + '.rvt'); shutil.copyfile(src, d)
    o = olefile.OleFileIO(d, write_mode=True)
    data = bytearray(o.openstream(stream).read()); new = fn(data); assert len(new) == len(data)
    o.write_stream(stream, bytes(new)); o.close(); print('%s\t%s\t%s' % (name, d, sha8(d)), flush=True)
def flip(i):
    def f(b): b[i if i >= 0 else len(b) + i] ^= 1; return b
    return f
rung('L8a', 'Global/ElemTable', lambda b: b)
rung('L8b', 'Global/ElemTable', flip(-1))
o = olefile.OleFileIO(src); n = len(o.openstream('Global/Latest').read()); o.close()
rung('L7b', 'Global/Latest', flip(n // 2))
