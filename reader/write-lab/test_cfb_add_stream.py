"""cfb.add_stream: a new stream under an existing storage (Revit adds Partitions/N on some saves).
1) synthetic: storages with 0..40 children, add one: the rebuilt child tree is a valid CFB red-black tree (order, colours, black height).
2) Autodesk Construction 2026 template: add Partitions/<max+1>, write, read back with cfb AND olefile: new stream present byte-exact,
   every other stream byte-identical. Run: python3 test_cfb_add_stream.py [TEMPLATE.rte]"""
import os, sys, struct, io
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cfb

def synth(n):
    c = cfb.CFB.__new__(cfb.CFB); c.entries = []
    def ent(name, typ):
        e = cfb.Entry(); e.idx = len(c.entries); e.name = name; e.type = typ; e.left = e.right = e.child = cfb.NOSTREAM; e.color = 1
        r = bytearray(128); nb = name.encode('utf-16le') + b'\0\0'; r[:len(nb)] = nb; struct.pack_into('<H', r, 64, len(nb)); r[66] = typ; e.raw = bytes(r)
        e.data = b'' if typ == 2 else None; c.entries.append(e); return e
    root = ent('Root Entry', 5)
    kids = [ent('S%d' % (k * 7 % 41), 2) for k in range(n)]
    # existing children as a degenerate (right-leaning, all black) chain: add_stream must not depend on the old shape
    ks = sorted(kids, key=lambda k: cfb._cfb_key(k.name))
    for a, b in zip(ks, ks[1:]): a.right = b.idx
    root.child = ks[0].idx if ks else cfb.NOSTREAM
    c.path = lambda e: e.name
    return c, root

def main():
    for n in range(0, 41):
        c, root = synth(n)
        cfb.add_stream(c, '', 'NEW', b'x')
        ok, why = cfb.rb_check(c, root.child); assert ok, (n, why)
        seen = []
        def walk(i):
            if i == cfb.NOSTREAM: return
            e = c.entries[i]; walk(e.left); seen.append(e.name); walk(e.right)
        walk(root.child); assert len(seen) == n + 1 and 'NEW' in seen, (n, seen)
    print('synthetic 0..40 ok')
    src = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser('~/rvt-research/corpus/2026/77_Construction-DefaultMetric.rte')
    if not os.path.exists(src): print('SKIP real-file part (no %s)' % src); return
    buf = open(src, 'rb').read(); c = cfb.CFB(buf); s0 = {k: bytes(v.data) for k, v in c.streams().items()}
    parts = sorted(int(k.split('/')[1]) for k in s0 if k.startswith('Partitions/'))
    newname = str(parts[-1] + 1); payload = os.urandom(20000)
    tmpl = c.streams()['Partitions/%d' % parts[-1]]
    cfb.add_stream(c, 'Partitions', newname, payload, template=tmpl)
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        out = os.path.join(td, 'o.rte'); cfb.write(c, out); ob = open(out, 'rb').read()
    c2 = cfb.CFB(ob); s1 = {k: bytes(v.data) for k, v in c2.streams().items()}
    assert set(s1) == set(s0) | {'Partitions/' + newname}, set(s1) ^ set(s0)
    assert s1['Partitions/' + newname] == payload
    assert all(s1[k] == s0[k] for k in s0)
    par = next(e for e in c2.entries if e.type == 1 and e.name == 'Partitions')
    ok, why = cfb.rb_check(c2, par.child); assert ok, why
    import olefile
    o = olefile.OleFileIO(io.BytesIO(ob))
    assert o.openstream(['Partitions', newname]).read() == payload
    for k in s0: assert o.openstream(k.split('/')).read() == s0[k], k
    print('real file ok: %s + Partitions/%s, %d streams byte-identical, olefile agrees' % (os.path.basename(src), newname, len(s0)))

if __name__ == '__main__':
    main()
