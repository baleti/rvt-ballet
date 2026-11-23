#!/usr/bin/env python3
"""rvt_outline_shift.py BASE OUT EID: print the element's header Outline.m_minmax and zone-cache GRep.m_bBox in BASE and OUT as JSON
(c7x-opusmoves 2026-11-24): the displacement witness of a roof/floor move (no Location; Revit reads its bounding box from these caches,
VM j23: a move that left them stale read back as not moved). Values are read from the bytes (decoder log values are cut at 60 chars)."""
import os, sys, json, struct
sys.path.insert(0, os.path.expanduser(os.environ.get('SAVEGATE_RVT_LIB') or '~/rvt-research/write-lab'))
import rvtgen


def boxes(path, eid):
    g0 = rvtgen.Gen(path); pn = g0.e.trace(eid)[0]; g = g0 if pn == g0.pn else rvtgen.Gen(path, part=pn)
    T = g.template(eid); h = bytes(T['hdr'])
    ol = [list(struct.unpack_from('<6d', h, o)) for n, o, e, v in T['hlog'] if n == 'Outline.m_minmax' and e - o == 48]
    zb = []
    for st, ln in g.locate(eid)['zone']:
        d = g.e.m.dec; d.log = []; d.trace = True; d.record(g.bj, st, False)
        zb += [list(struct.unpack_from('<6d', g.bj, l[2])) for l in d.log if l[1] == 'GRep.m_bBox' and l[3] - l[2] == 48]
    return {'outline': ol, 'zone': zb}


if __name__ == '__main__':
    e = int(sys.argv[3])
    print(json.dumps({'base': boxes(sys.argv[1], e), 'out': boxes(sys.argv[2], e)}))
