"""rvt_linkadd_verify_u32.py SRC OUT: exact oracle for a Revit 2021-2023 link-instance add made by rvt_linkadd_clone_u32. Reads the two new ids, the clock word and the History GUID from OUT,
rebuilds the add from SRC (the cloned instance = the source pair whose header records equal the new ones with the ids swapped) and requires OUT to be BYTE-IDENTICAL to the rebuild. Exit 0 = exact add of one instance; otherwise prints why. Offline research tool, not Revit-verified."""
import sys, os, subprocess, tempfile, struct
for p in ('~/rvt-research', '~/rvt-research/write-lab', '~/src/rvt-extract/tools'): sys.path.insert(0, os.path.expanduser(p))
def fail(m): print('VERIFY FAILED:', m); sys.exit(1)
def main(src, out):
    import olefile, rvtfmt, rvtw, rvt_incr_append as RI, rvt_linkadd_clone_u32 as C
    O = olefile.OleFileIO; g = lambda f, n: rvtfmt.inflate_stream(O(f).openstream(n).read())[1]
    pn = lambda f: [s[1] for s in O(f).listdir() if s[0] == 'Partitions'][0]
    ps = C.cat(rvtw.Stream(O(src).openstream('Partitions/' + pn(src)).read()).payload); po = C.cat(rvtw.Stream(O(out).openstream('Partitions/' + pn(out)).read()).payload)
    if int(pn(out)) != int(pn(src)) + 1: fail('partition stream is not N -> N+1')
    Hs, Ho = C.lists(ps)[0], C.lists(po)[0]; new = sorted(set(Ho) - set(Hs))
    if len(new) != 2 or new[1] != new[0] + 1 or set(Hs) - set(Ho): fail('output adds %s, expected one consecutive pair and removes nothing' % new[:4])
    hist = g(out, 'Global/History'); guid = hist[870:886]; hs = g(src, 'Global/History')
    inc_s, inc_o = g(src, 'Global/DocumentIncrementTable'), g(out, 'Global/DocumentIncrementTable')
    z = RI.increment_append(inc_s, 2, 0); d = [i for i in range(min(len(z), len(inc_o))) if z[i] != inc_o[i]]
    clock = struct.unpack_from('<I', inc_o, d[0])[0] if d else 0
    Ho_, Hs_ = Ho, Hs; pk = lambda x: struct.pack('<I', x)
    def stub(P, D, i): return P[D[i][0]:D[i][1]]
    cands = [c for c in Hs if c != C.NEG and c + 1 in Hs and stub(po, Ho, new[0]).replace(pk(new[0]), pk(c)) == stub(ps, Hs, c) and stub(po, Ho, new[1]).replace(pk(new[1]), pk(c + 1)).replace(pk(new[0]), pk(c)) == stub(ps, Hs, c + 1)][:5]
    if not cands: fail('no source record pair matches the new header records')
    tmp = tempfile.mkdtemp(); ba = open(out, 'rb').read(); last = None
    for c, fl in [(c, fl) for c in cands for fl in ([], ['--v23'])]:
        t = tmp + '/t.rvt'
        r = subprocess.run([sys.executable, os.path.expanduser('~/src/rvt-extract/tools/rvt_linkadd_clone_u32.py'), src, t, '--inst', str(c), '--new1', str(new[0]), '--new2', str(new[1]), '--clock', str(clock), '--guid', guid.hex(), '--experimental'] + fl, capture_output=True, text=True)
        if r.returncode == 0 and os.path.exists(t):
            if open(t, 'rb').read() == ba: print('VERIFY OK: output is byte-identical to the exact rebuild of the add of %s from source record %s%s' % (new, c, ' (2023 variant)' if fl else '')); return 0
            last = c; os.remove(t)
    fail('no rebuild from the %d matching source pair(s) reproduces the output byte for byte%s' % (len(cands), ' (a rebuild from %s differed)' % last if last else ''))
if __name__ == '__main__':
    try: sys.exit(main(*sys.argv[1:3]))
    except SystemExit: raise
    except Exception as e: fail('unreadable or damaged output (%s: %s)' % (type(e).__name__, e))
