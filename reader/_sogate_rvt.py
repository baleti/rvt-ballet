"""Import this BEFORE any 'from dwgfast import ...'. A truncated native module (interrupted install, full disk) makes dlopen map pages beyond EOF and the whole process dies with SIGBUS, which no try/except can catch. This checks every rvt_core* .so found on sys.path (ELF64 little endian: program and section headers and all segments must lie inside the file) and, if one is inconsistent, sets RVT_NOFAST=1 so the pure Python paths are used. Pure Python, cheap (reads at most 64 bytes + headers)."""
import os, sys, struct
NAMES = ('rvt_core',)
def _elf_ok(p):
    try:
        size = os.path.getsize(p)
        with open(p, 'rb') as f:
            h = f.read(64)
            if len(h) < 64 or h[:4] != b'\x7fELF': return False
            if h[4] != 2 or h[5] != 1: return True       # not ELF64 LE: cannot judge, let the import decide
            phoff, shoff = struct.unpack_from('<QQ', h, 32); phes, phn, shes, shn = struct.unpack_from('<HHHH', h, 54)
            if shoff + shes * shn > size or phoff + phes * phn > size: return False
            f.seek(phoff); ph = f.read(phes * phn)
            for i in range(phn):
                _t, _fl, off, _va, _pa, fsz, _msz, _al = struct.unpack_from('<IIQQQQQQ', ph, i * phes)
                if off + fsz > size: return False
        return True
    except OSError: return False
def check():
    if os.environ.get('RVT_NOFAST'): return True
    for d in list(sys.path):
        try: ents = os.listdir(d or '.')
        except OSError: continue
        for e in ents:
            if e.endswith('.so') and e.split('.')[0] in NAMES and not _elf_ok(os.path.join(d or '.', e)):
                os.environ['RVT_NOFAST'] = '1'; return False
    return True
OK = check()
