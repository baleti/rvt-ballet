"""partition_tail rule: when the writer rewrites the LAST member of a partition, the trailing frame after it (the partition 'tail') must carry the new
member size + 8 at bytes 2..6; everything else of the tail must stay the source's, followed only by zeros.
Evidence (c5x-opusyears 2026-11-22, local real 2022 project, ids only): a move whose record sits in the last member of Partitions/2 was REFUSED by the
whole-tail equality check although the output tail differed ONLY at offset 2 (own size) and the added bytes were zeros (false refusal, safe direction).
Reproducer on an Autodesk sample (Construction 2022 template): re-pack the last member of its element partition exactly as the writer does
(wledit/wlpart rebuild) -> the old rule refuses, partition_tail_ok accepts; a changed tail byte beyond the frame field or a wrong size value is still refused."""
import os, sys, glob, tempfile, shutil, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research/write-lab', '~/rvt-research')]


def test_partition_tail_last_member():
    f = glob.glob(os.path.expanduser('~/rvt-research/corpus/2022/*Construction-DefaultMetric.rte'))
    if not f: print('skip'); return
    import wledit, cfb, rvtw, wlpart
    from savegate import adapters
    T = tempfile.mkdtemp()
    try:
        ed = wledit.Editor(f[0]); pn = next(iter(ed.m.parts)); pt = ed.part(pn); pt.mem[-1]['dirty'] = True
        out = T + '/o.rte'; ed.save(out)
        A = cfb.CFB(open(f[0], 'rb').read()).streams(); B = cfb.CFB(open(out, 'rb').read()).streams()
        da, db = bytes(A[pn].data), bytes(B[pn].data)
        ta, tb = bytes(wlpart.Partition(rvtw.Stream(da)).tail), bytes(wlpart.Partition(rvtw.Stream(db)).tail)
        assert ta.rstrip(b'\0') != tb.rstrip(b'\0'), 'the re-packed last member kept its size: case not exercised'
        print('old whole-tail rule refuses (differing offsets %s)' % [i for i in range(min(len(ta), len(tb))) if ta[i] != tb[i]][:8])
        assert adapters.partition_tail_ok(da, db), 'rewritten last member with the correct own-size field refused'
        # negative cases on a tail-only mutation of the output stream: a byte beyond the frame field, and a wrong size value
        s = rvtw.Stream(db); P = bytearray(s.payload); p0 = wlpart.Partition(s); te = p0.mem[-1]['end']
        for off, why in ((te + 10, 'tail byte beyond the size field'), (te + 2, 'wrong own-size value')):
            Q = bytearray(P); Q[off] ^= 0x5a; s2 = rvtw.Stream(db); 
            try: d2 = s2.build(bytes(Q))
            except TypeError: d2 = s2.build(bytes(Q), N_last=None, keep_spare=False)
            assert not adapters.partition_tail_ok(da, d2), why + ' accepted'
            print('refused:', why)
        print('PASS')
    finally: shutil.rmtree(T, ignore_errors=True)


if __name__ == '__main__': test_partition_tail_last_member()
