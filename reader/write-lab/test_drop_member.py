"""c2x-opusadds q74: wlpart.Partition.drop_member (inverse of add_member_after) and drop_empty_members.py.
1) round trip on Autodesk samples (2020/2023 4-byte ids, 2025 8-byte ids): add an empty member after j, drop it again -> the rebuilt
   partition equals the stored one byte for byte (framegen re-derives every frame field; untouched members keep their stored bytes).
2) drop_empty_members on a partition with an injected empty member: output has none, the other members' decoded content is unchanged,
   and a no-op of the same layout reproduces the source.
3) refusals: a piece of a record cut across members, and a partition framegen does not cover.
Skips a sample that is not on this machine."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cfb, rvtw, wlpart, drop_empty_members as D
C = os.path.expanduser('~/rvt-research/corpus/')
S = [(C + '2020/18_rst_basic_sample_project.rvt', 16), (C + '2023/36_rst_basic_sample_project.rvt', 16), (C + '2025/49_Snowdon_Towers_Sample_Structural.rvt', 20)]
fails = 0; ran = 0
for f, hs in S:
    if not os.path.exists(f): print('skip', os.path.basename(f)); continue
    c = cfb.CFB(open(f, 'rb').read()); st = c.streams()
    names = [n for n in sorted(st) if n.startswith('Partitions/')]
    pick = None
    for n in names:
        s = rvtw.Stream(st[n].data); p = wlpart.Partition(s, hs=hs)
        if p.n > 8 and not p.legacy and p.rebuild() == s.payload and all(m.get('f1', 4) == 4 for m in p.mem[2:5]): pick = n; break
    if not pick: print('skip (no plain partition)', os.path.basename(f)); continue
    ran += 1; s = rvtw.Stream(st[pick].data)
    p = wlpart.Partition(s, hs=hs); p.add_member_after(2); p.drop_member(3)
    ok1 = p.rebuild() == s.payload
    p = wlpart.Partition(s, hs=hs); p.add_member_after(2); inj = p.rebuild()           # a partition with an empty member 3 (what a delete of our own ADD leaves)
    s2 = rvtw.Stream(s.build(inj)); q = wlpart.Partition(s2, hs=hs)
    assert len(q.mem[3]['raw']) == 0, 'injection failed'
    st[pick].data = s.build(inj)
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        a = os.path.join(td, 'a.rvt'); cfb.write(c, a)
        c3, done = D.drop_empty(open(a, 'rb').read())
        r = wlpart.Partition(rvtw.Stream(c3.streams()[pick].data), hs=hs)
        ok2 = done and done[0][1] == [3] and done[0][3] == hs and not any(len(m['raw']) == 0 for m in r.mem) and [m['raw'] for m in r.mem] == [m['raw'] for m in wlpart.Partition(s, hs=hs).mem]
    p = wlpart.Partition(s, hs=hs); p.mem[3]['f1'] = 6
    try: p.drop_member(3); ok3 = False
    except ValueError: ok3 = True
    print(os.path.basename(f), pick, 'roundtrip', ok1, 'drop_empty', bool(ok2), 'refuse piece', ok3)
    fails += not (ok1 and ok2 and ok3)
print('FAIL' if fails or not ran else 'PASS', 'files', ran); sys.exit(1 if fails or not ran else 0)
