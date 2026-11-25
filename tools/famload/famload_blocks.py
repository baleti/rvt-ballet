"""Load .rfa, step 2 (research, c6x-opusfams 2026-11-25, OPUS-FAMS 25-28): copy the family's region-2 partition blocks from Revit's own load result.
usage: famload_blocks.py REVIT_AFTER.rvt REVIT_BASE.rvt TARGET_FROM_fam_rebase.rvt OUT.rvt DELTA
Revit VM: HVAC 2024/2025/2026 vendor originals judge1 PASS + family placeable/editable/reopens. Autodesk samples / synthetic only."""
# WA = Revit's own load result, WB = its base, TGT = fam_rebase output on another base, OUT.
# Pure insertions of Revit members (runs of after-members whose raw is absent from the base, bounded by members that ARE adjacent in the base) are
# id-remapped (lo..hi by DELTA, default = TGT nextid logic passed in), recompressed and spliced between the target members with the same raw anchors.
import os, sys, struct
sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research/write-lab', '~/rvt-research')] + [os.path.dirname(os.path.abspath(__file__))]
import cfb as C2, rvtw, rvtgen, rebase as RB, wledit
def load(f):
    c = C2.CFB(open(f, 'rb').read()); pn = max((n for n in c.streams() if n.startswith('Partitions/')), key=lambda n: len(c.streams()[n].data))
    S = rvtw.Stream(c.streams()[pn].data); P = S.payload; mem = []; i = P.find(rvtw.GZ)
    while i >= 0 and i < len(P):
        raw, end = rvtw.read_member(P, i); mem.append((i, end, raw)); i = P.find(rvtw.GZ, end)
    return c, pn, S, P, mem
def main():
    WA, WB, TGT, OUT = sys.argv[1:5]; delta = int(sys.argv[5])
    def gen(f):
        ps = sorted((n for n in C2.CFB(open(f, 'rb').read()).streams() if n.startswith('Partitions/')), key=lambda n: int(n.split('/')[1])); os.environ['PART'] = ps[-1]; return rvtgen.Gen(f)
    lo = gen(WB).nextid; hi = gen(WA).nextid - 1; W = gen(TGT).W; print('witness id block', lo, hi, 'delta', delta, 'id width', W, flush=True)
    cr, pr, Sr, R, mr = load(WA); cb, pb, Sb, Bp, mb = load(WB); cv, pv, Sv, V, mv = load(TGT)
    bidx = {}; [bidx.setdefault(raw, []).append(j) for j, (_, _, raw) in enumerate(mb)]
    vidx = {}; [vidx.setdefault(raw, []).append(j) for j, (_, _, raw) in enumerate(mv)]
    runs = []; j = 0
    while j < len(mr):
        if mr[j][2] in bidx: j += 1; continue
        a = j
        while j < len(mr) and mr[j][2] not in bidx: j += 1
        b = j
        ok = a > 0 and b < len(mr) and len(bidx[mr[a - 1][2]]) == 1 and len(bidx.get(mr[b][2], [])) == 1 and bidx[mr[b][2]][0] == bidx[mr[a - 1][2]][0] + 1
        print('run of new members', a, '..', b - 1, 'bytes', sum(len(mr[k][2]) for k in range(a, b)), 'pure insertion' if ok else 'NOT a pure insertion (block 1 / modified): left to fam_rebase')
        if ok: runs.append((a, b))
    pieces = []; cur = 0; plan = []
    for a, b in runs:
        kb = vidx.get(mr[a - 1][2]); ka = vidx.get(mr[b][2])
        if not (kb and ka and len(kb) == 1 and len(ka) == 1 and ka[0] == kb[0] + 1): sys.exit('REFUSED: anchors of run %d..%d not found adjacent in the target (%s, %s); nothing written' % (a, b - 1, kb, ka))
        plan.append((ka[0], a, b))
    for k, a, b in sorted(plan):
        fr0 = bytearray(R[mr[a - 1][1]:mr[a][0]]); struct.pack_into('<I', fr0, 2, (mv[k - 1][1] - mv[k - 1][0]) + 8)
        frames = [fr0]; mems = []
        for j in range(a, b):
            raw, n = RB.remap_ids(bytes(mr[j][2]), lo, hi, delta, W); mems.append(rvtw.gz_member(raw, R[mr[j][0]:mr[j][0] + 10], None)); frames.append(bytearray(R[mr[j][1]:mr[j + 1][0]]))
        for i, mem in enumerate(mems):
            struct.pack_into('<I', frames[i + 1], 2, len(mem) + 8)
            if len(frames[i]) == 32: struct.pack_into('<I', frames[i], 16, len(mem) + 8)
            elif len(frames[i]) == 220: struct.pack_into('<I', frames[i], 204, len(mem) + 8)
            else: sys.exit('REFUSED: unknown frame size %d' % len(frames[i]))
        last = frames[-1]; nxt = (mv[k][1] - mv[k][0]) + 8
        if len(last) == 32: struct.pack_into('<I', last, 16, nxt)
        elif len(last) == 220: struct.pack_into('<I', last, 204, nxt)
        else: sys.exit('REFUSED: unknown frame size %d' % len(last))
        span = b''.join(bytes(frames[i]) + mems[i] for i in range(len(mems))) + bytes(last)
        pieces.append(V[cur:mv[k - 1][1]]); pieces.append(span); cur = mv[k][0]; print('spliced', b - a, 'members before target member', k, flush=True)
    pieces.append(V[cur:]); NP = b''.join(pieces)
    NP = wledit._shrinkpad(NP, Sv, partition=True)
    if len(NP) > Sv.full * rvtw.PAGE_PAYLOAD + getattr(Sv, 'cap_last', 0): NP = NP + b'\0' * ((-len(NP)) % rvtw.PAGE_PAYLOAD)
    cv.streams()[pv].data = Sv.build(NP, keep_spare=False)
    assert not os.path.exists(OUT); C2.write(cv, OUT); print('ok', OUT, 'runs', len(plan))

if __name__ == '__main__':
    main()
