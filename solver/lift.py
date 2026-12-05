"""Level 3 (Revit-in-the-loop) lift: carry ONLY the planned elements' storage (element header, record, zone items) from a
Revit-made twin into a copy of the original. The twin must be Revit's own save of the SAME document with the edit performed
(e.g. tools/rvt_diff_vm.py base/after). Precondition checked: for every lifted element the original equals the twin's
no-edit base (same header/record/zone bytes), else the lift would mix two document states -> refuse.
usage: python3 -m solver.lift ORIG.rvt TWIN_BASE.rvt TWIN_AFTER.rvt OUT.rvt EID[,EID...]   (Autodesk samples / synthetic only)
Single-partition files only for now (Gen edits one partition)."""
import os, sys, struct, hashlib
for _l in ('~/rvt-research/edit-lab', '~/rvt-research/write-lab'):
    _p = os.path.expanduser(_l)
    if _p not in sys.path: sys.path.insert(0, _p)


class LiftRefused(Exception):
    pass


def storage(g, eid):
    """(hdr bytes, rec bytes without A, [zone item records without A])"""
    T = g.template(eid); L = g.locate(eid); bj = g.bj
    return T['hdr'], T['rec'][4:], [bytes(bj[s + 4:s + l]) for s, l in L['zone']], L


def _replace_record(g, start, ln, new_wo_A):
    """replace the record at partition offset start (length ln incl. its A link) by new_wo_A (id..body), keep this file's A,
    restamp (length + Adler), rewrite the next record's A link."""
    import rvtgen
    old = bytes(g.bj[start:start + ln]); r = g.stamp(old[:4] + new_wo_A); pt = g.pt
    def f(i=start, ln=ln, r=r, old=old):
        pt.replace(i + ln, 4, struct.pack('<I', len(r) - g.hs))
        rvtgen._spans(pt, i, old, r)
    g.edits = getattr(g, 'edits', []) + [(start + ln + 0.5, f)]


def lift(orig, tbase, tafter, out, eids, check_base=True):
    import rvtgen_e as rvtgen
    if os.path.exists(out) and os.path.samefile(orig, out): raise LiftRefused('output is the input file')
    go, ga = rvtgen.Gen(orig), rvtgen.Gen(tafter)
    gb = rvtgen.Gen(tbase) if check_base else None
    log = []
    for e in eids:
        ho, ro, zo, L = storage(go, e)
        if gb is not None:
            hb, rb, zb, _ = storage(gb, e)
            if (ho, ro, zo) != (hb, rb, zb): raise LiftRefused('element %d differs between the original and the twin base: the twin is not of this document state' % e)
        ha, ra, za, _ = storage(ga, e)
        if len(za) != len(zo): raise LiftRefused('element %d: zone item count %d -> %d (structure change not supported)' % (e, len(zo), len(za)))
        n = 0
        if ra != ro: go.replace_existing(e, rec=ro[:0] + b'\0\0\0\0' + ra); n += 1
        if ha != ho: go.replace_existing(e, hdr=ha); n += 1
        for (s, l), zi_o, zi_a in zip(L['zone'], zo, za):
            if zi_o != zi_a: _replace_record(go, s, l, zi_a); n += 1
        log.append((e, n))
    go.commit(out)
    return log


if __name__ == '__main__':
    a = sys.argv[1:]
    print(lift(a[0], a[1], a[2], a[3], [int(x) for x in a[4].split(',')]))
