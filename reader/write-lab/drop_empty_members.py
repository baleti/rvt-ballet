"""c2x-opusadds q74 (lab): drop partition members that decode to 0 bytes (left by a delete of our own ADD: the records filled members of their own;
Revit refuses a file with an empty member, VM c2x-q62j). Every other member keeps its stored bytes; framegen derives the frames.
usage: drop_empty_members.py IN OUT   (OUT must not exist)"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cfb, rvtw, wlpart, wledit

def drop_empty(buf):
    c = cfb.CFB(buf); done = []
    for name, e in sorted(c.streams().items()):
        if not name.startswith('Partitions/'): continue
        s = rvtw.Stream(e.data)
        if not any(len(m['raw']) == 0 for m in wlpart.Partition(s).mem): continue
        hs = [h for h in (16, 20) if wlpart.Partition(s, hs=h).rebuild() == s.payload]      # self-check: the no-op rebuild must reproduce the stored partition byte for byte (framegen agrees with every frame)
        if len(hs) != 1: raise ValueError('%s: no record header size reproduces the stored frames (%s); refusing' % (name, hs))
        p = wlpart.Partition(s, hs=hs[0]); em = [i for i, m in enumerate(p.mem) if len(m['raw']) == 0]
        for i in reversed(em): p.drop_member(i)
        payload = p.rebuild()
        chk = wlpart.Partition(rvtw.Stream(s.build(payload)), hs=hs[0])
        if any(len(m['raw']) == 0 for m in chk.mem): raise ValueError('%s: empty member after drop' % name)
        if b''.join(bytes(m['raw']) for m in chk.mem) != b''.join(bytes(m['raw']) for m in wlpart.Partition(s, hs=hs[0]).mem): raise ValueError('%s: decoded content changed by the drop' % name)      # c2x-opusadds q93: dropping EMPTY members must not change one decoded byte
        if chk.rebuild() != chk.st.payload[:len(chk.rebuild())] or len(chk.mem) != p.n: raise ValueError('%s: the output partition does not rebuild byte-exact (frames not self-consistent)' % name)      # same no-op self-check as the input
        payload = wledit._shrinkpad(payload, s, partition=True)      # same page layout rules as the proven writer (wledit.Editor.save)
        if len(payload) > s.full * rvtw.PAGE_PAYLOAD + getattr(s, 'cap_last', 0): payload += b'\0' * ((-len(payload)) % rvtw.PAGE_PAYLOAD)
        e.data = s.build(payload, keep_spare=False); done.append((name, em, p.n, hs[0]))
    return c, done

if __name__ == '__main__':
    src, dst = sys.argv[1:3]
    if os.path.exists(dst): sys.exit('OUT exists')
    c, done = drop_empty(open(src, 'rb').read())
    if not done: sys.exit('no empty member')
    cfb.write(c, dst); print('dropped', done)
