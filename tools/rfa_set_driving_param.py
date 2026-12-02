#!/usr/bin/env python3
"""rfa_set_driving_param.py IN.rfa OUT.rfa EXTRUSION_EID NEW_VALUE   (LAB TOOL, not wired into any product path)

Changes the family parameter that DRIVES an extrusion's end offset (the extrusion's R record holds one ParamIdPair), the way Revit does when the
parameter value is set through FamilyManager (Revit 2024 twins pd_0..2, c6x-opusfams 2026-12-02 item 44): only 5 records change, none added or removed:
  Family record: the parameter value stored twice (two unaligned doubles equal to the old value) + record stamp;
  ExtrusionElem: the same end-offset edit as rfa_set_extrusion_end (Z item, header, R value, Z state byte by zstate_model);
  three neighbour records only get the previous-record-size prefix of Revit's own re-ordering (layout, not content; our in-place write keeps the order).
Refuses unless: exactly one ParamIdPair on the extrusion, exactly two doubles equal to the old value in the Family record and none elsewhere outside
the extrusion, and every rfa_set_extrusion_end guard passes."""
import sys, os, struct, json, subprocess
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rvtballet import segedit as SE
import rfa_set_extrusion_end as EXT


def family_ids(path):
    r = subprocess.run([sys.executable, '-m', 'rvtballet.cli', 'query', 'collect', path, '--class', 'Family', '--json'], capture_output=True, text=True, timeout=600,
                       cwd=os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'), env=dict(os.environ, RVT_CORE_NOCACHE='1'))
    return [e['id'] for e in json.loads(r.stdout or '[]')]


def main(a):
    try: src, dst, eid, new = a[0], a[1], int(a[2]), float(a[3])
    except (ValueError, IndexError) as e: print('refused: bad arguments (%s)' % e); return 2
    try:
        s0 = SE.Session(src); i, r, log, q = s0.trace(eid)
        pairs = [l for l in log if l[1].startswith('ParamIdPair.')]
        if len([l for l in pairs if l[1].endswith('m_famParamId')]) != 1: raise SE.Refused('extrusion %d holds %d ParamIdPair associations (need exactly one, driving the end offset)' % (eid, len(pairs)))
        fams = family_ids(src)
        if not fams: raise SE.Refused('no Family record found')
    except SE.Refused as e: print('refused:', e); return 2
    except Exception as e: print('refused: input could not be read (%s: %s)' % (type(e).__name__, str(e)[:80])); return 2

    def hook(s, old, nv):
        ob = struct.pack('<d', old); cand = []
        for f in fams:      # the family document's own Family record holds the parameter value; other Family records (loaded/system families) must not
            fi, fr, flog, fq = s.trace(f); rec = s.J.get(fi, fq - fi); hits = [k for k in range(len(rec) - 7) if abs(struct.unpack_from('<d', rec, k)[0] - old) <= 1e-12]      # the Z copy of the end may sit 1 ulp off the typed value
            if hits: cand.append((f, fi, fr, fq, hits))
        if len(cand) != 1 or len(cand[0][4]) != 2: raise SE.Refused('old value %r found in %d Family records with %s copies (measured: exactly one record, 2 copies)' % (old, len(cand), [len(c[4]) for c in cand]))
        fid, fi, fr, fq, hits = cand[0]
        s._modify(fi, fq, fr, [(fi + k, 8, struct.pack('<d', nv)) for k in hits], 'driving family parameter value')
    return EXT.main([src, dst, str(eid), repr(new)], _allow_assoc=True, _session_hook=hook)


if __name__ == '__main__': sys.exit(main(sys.argv[1:]) if len(sys.argv) == 5 else print(__doc__) or 2)
