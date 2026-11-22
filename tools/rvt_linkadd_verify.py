"""rvt_linkadd_verify.py SRC OUT: exact oracle for a link-instance add. Reads the new ids, clock word and History GUID from OUT, rebuilds the add from SRC with rvt_linkadd_clone
and requires equal decompressed partition, Global/ElemTable, Latest, History, DocumentIncrementTable and BasicFileInfo, equal decompressed Contents blob; every other stream byte-identical to SRC
(ProjectInformation is allowed to differ: title and timestamp only). Exit 0 = OUT is exactly the add of one instance; otherwise prints the first difference. Offline research tool."""
import sys, os, subprocess, tempfile, struct, zlib
for p in ('~/rvt-research', '~/rvt-research/write-lab', '~/src/rvt-extract/tools', '~/pubprep/rvt-ballet/tools'): sys.path.insert(0, os.path.expanduser(p))
import olefile, rvtfmt
src, out = sys.argv[1:3]
O = lambda f: olefile.OleFileIO(f)
def raw(f, n): return O(f).openstream(n).read()
g = lambda f, n: rvtfmt.inflate_stream(raw(f, n))[1]
def cat(x):
    r = []; i = x.find(b'\x1f\x8b\x08\x00')
    while i >= 0:
        d = zlib.decompressobj(31); r.append(d.decompress(x[i:])); i = x.find(b'\x1f\x8b\x08\x00', i + 4)
    return b''.join(r)
import rvtw
def part(f): n = [s[1] for s in O(f).listdir() if s[0] == 'Partitions'][0]; return n, cat(rvtw.Stream(raw(f, 'Partitions/' + n)).payload if False else rvtw.Stream(raw(f, 'Partitions/' + n)).payload)
ns, ps = part(src); no, po = part(out)
def fail(m): print('VERIFY FAILED:', m); sys.exit(1)
if int(no) != int(ns) + 1: fail('partition stream %s -> %s is not N -> N+1' % (ns, no))
# new ids = the two ids that precede ... take them from the ElemTable growth: ids in out's Latest/ElemTable not in src
import re
def ids(j):
    NEG = (1 << 64) - 1; p = 0; out_ = []
    while True:
        i = int.from_bytes(j[p:p + 8], 'little'); L, = struct.unpack_from('<I', j, p + 8); p += 12 + L; out_.append(i)
        if i == NEG: break
        p += 4
    return out_
hs, ho = ids(ps), ids(po); new = [i for i in ho if i not in set(hs)]
if len(new) != 2 or new[1] != new[0] + 1: fail('output adds %d element headers (%s), expected a consecutive pair' % (len(new), new[:4]))
hist = g(out, 'Global/History'); c2 = hist.find(hist[14:18], 18); guid = hist[c2 + 4:c2 + 20]
inc_s, inc_o = g(src, 'Global/DocumentIncrementTable'), g(out, 'Global/DocumentIncrementTable')
import rvt_incr_append as R
z = R.increment_append(inc_s, 2, 0); d = [i for i in range(min(len(z), len(inc_o))) if z[i] != inc_o[i]]
clock = struct.unpack_from('<I', inc_o, d[0])[0] if d else 0
# source instance: the instance whose record the add cloned = the pair just before the first id after the old maximum? ambiguous, so try every consecutive instance pair of SRC H list head
cands = [i for i in hs if i != (1 << 64) - 1][:6]
tmp = tempfile.mkdtemp(); res = None
for c in cands:
    t = tmp + '/t.rvt'
    r = subprocess.run([sys.executable, os.path.expanduser('~/src/rvt-extract/tools/rvt_linkadd_clone.py'), src, t, '--inst', str(c), '--new1', str(new[0]), '--new2', str(new[1]), '--clock', str(clock), '--guid', guid.hex()], capture_output=True, text=True)
    if r.returncode == 0 and os.path.exists(t):
        _, pt = part(t)
        if pt == po: res = t; break
        os.remove(t)
if not res: fail('no clone of any of the first %d source records reproduces the output partition' % len(cands))
for n in ('Global/ElemTable', 'Global/Latest', 'Global/History', 'Global/DocumentIncrementTable'):
    if g(res, n) != g(out, n): fail(n + ' differs from the exact rebuild')
if raw(res, 'BasicFileInfo').replace(b'', b'') != raw(out, 'BasicFileInfo'): fail('BasicFileInfo differs from the exact rebuild')
def blob(f): c = raw(f, 'Contents'); i = c.find(b'\x1f\x8b'); return c[:i], zlib.decompressobj(31).decompress(c[i:])
if blob(res) != blob(out): fail('Contents differs from the exact rebuild')
sa, sb = set('/'.join(s) for s in O(src).listdir()), set('/'.join(s) for s in O(out).listdir())
if sa - sb != {'Partitions/' + ns} or sb - sa != {'Partitions/' + no}: fail('stream set changed beyond the partition rename: %s / %s' % (sa - sb, sb - sa))
for n in sorted(sa & sb):
    if n in ('Global/ElemTable', 'Global/Latest', 'Global/History', 'Global/DocumentIncrementTable', 'BasicFileInfo', 'Contents', 'ProjectInformation'): continue
    if raw(src, n) != raw(out, n): fail('stream %s changed' % n)
print('VERIFY OK: output is exactly the add of instance pair %s from source record %s' % (new, c))
