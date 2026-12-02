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


END_PROP = {8: bytes.fromhex('b7b6f0ffffffffff'), 4: bytes.fromhex('b7b6f0ff')}      # ParamIdPair.m_elemPropId of Extrusion End (Revit 2024 fixture; 4-byte form assumed for W4, unmeasured)


def family_ids(path):
    r = subprocess.run([sys.executable, '-m', 'rvtballet.cli', 'query', 'collect', path, '--class', 'Family', '--json'], capture_output=True, text=True, timeout=600,
                       cwd=os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'), env=dict(os.environ, RVT_CORE_NOCACHE='1'))
    return [e['id'] for e in json.loads(r.stdout or '[]')]


def main(a):
    try: src, dst, eid, new = a[0], a[1], int(a[2]), float(a[3])
    except (ValueError, IndexError) as e: print('refused: bad arguments (%s)' % e); return 2
    try:
        if str(SE.file_version(src)) != '2024': raise SE.Refused('Revit year %s: driving-parameter edits measured on Revit 2024 only' % SE.file_version(src))
        s0 = SE.Session(src); i, r, log, q = s0.trace(eid)
        pairs = [l for l in log if l[1].startswith('ParamIdPair.')]
        if len([l for l in pairs if l[1].endswith('m_famParamId')]) != 1: raise SE.Refused('extrusion %d holds %d ParamIdPair associations (need exactly one, driving the end offset)' % (eid, len(pairs)))
        fams = family_ids(src)
        if not fams: raise SE.Refused('no Family record found')
        fp = [l for l in pairs if l[1].endswith('m_famParamId')][0]; ep = [l for l in pairs if l[1].endswith('m_elemPropId')]
        if not ep or s0.J.get(ep[0][2], ep[0][3] - ep[0][2]) != END_PROP[s0.ctx.W]: raise SE.Refused('the association does not drive the Extrusion End property (measured elemPropId %s)' % END_PROP[s0.ctx.W].hex())
        pid_bytes = s0.J.get(fp[2], fp[3] - fp[2]); pid = int.from_bytes(pid_bytes, 'little')
        # the parameter must drive ONLY this extrusion: the records containing its id must be exactly {a Family record, this extrusion, the parameter element}
        # (Revit 2024 twin fixture: [17, 2916, 2921]); any other user (another extrusion, a dimension label, a formula) would keep stale geometry/values
        occ = SE.occurrences(s0.sp, [pid_bytes])[pid_bytes]; owners = set()
        for e in sorted(s0.known_ids()):
            try: a0, _r, _l, b0 = s0.trace(e)
            except Exception: continue
            if any(a0 <= o < b0 for o in occ): owners.add(e)
        famset = owners & set(fams); users = sorted(owners - famset - {pid})
        if not (eid in users and pid in owners and len(famset) == 1): raise SE.Refused('family parameter %d is referenced by records %s: expected one Family record, the parameter element and the extrusions it drives' % (pid, sorted(owners)[:8]))
        # every other user must be an extrusion whose only association is this parameter on Extrusion End (Revit twin p2_two_b: all such ends move together)
        for u in users:
            if s0.template(u)['cls'] != 'ExtrusionElem': raise SE.Refused('family parameter %d also drives %d (%s), not an extrusion end' % (pid, u, s0.template(u)['cls']))
            ui, ur, ulog, uq = s0.trace(u); up = [l for l in ulog if l[1].startswith('ParamIdPair.')]
            uf = [l for l in up if l[1].endswith('m_famParamId')]; ue = [l for l in up if l[1].endswith('m_elemPropId')]
            if len(uf) != 1 or s0.J.get(uf[0][2], uf[0][3] - uf[0][2]) != pid_bytes or not ue or s0.J.get(ue[0][2], ue[0][3] - ue[0][2]) != END_PROP[s0.ctx.W]:
                raise SE.Refused('extrusion %d is associated differently (needs exactly this parameter on Extrusion End)' % u)
        yr = SE.file_version(src)
    except SE.Refused as e: print('refused:', e); return 2
    except Exception as e: print('refused: input could not be read (%s: %s)' % (type(e).__name__, str(e)[:80])); return 2

    if os.path.exists(dst): print('refused: output exists'); return 2
    try:
        s = SE.Session(src); olds = []
        for u in users: olds.append(EXT.patch_end(s, u, new, yr, _allow_assoc=True)[0])
        if max(olds) - min(olds) > 1e-12: raise SE.Refused('the driven extrusions hold different end offsets %s (expected the parameter value in each)' % olds)
        old = olds[0]; cand = []
        for f in fams:      # the family document's own Family record holds the parameter value; other Family records must not
            fi, fr, flog, fq = s.trace(f); rec = s.J.get(fi, fq - fi); hits = [k for k in range(len(rec) - 7) if abs(struct.unpack_from('<d', rec, k)[0] - old) <= 1e-12]
            if hits: cand.append((f, fi, fr, fq, hits))
        if len(cand) != 1 or len(cand[0][4]) != 2: raise SE.Refused('old value %r found in %d Family records with %s copies (measured: exactly one record, 2 copies)' % (old, len(cand), [len(c[4]) for c in cand]))
        fid, fi, fr, fq, hits = cand[0]
        s._modify(fi, fq, fr, [(fi + k, 8, struct.pack('<d', new)) for k in hits], 'driving family parameter value')
        s.write(dst, mode='fit')
    except SE.Refused as e: print('refused:', e); return 2
    except Exception as e: print('refused: %s: %s' % (type(e).__name__, str(e)[:100])); return 2
    print('ok: parameter %d -> %r, %d extrusion(s) %s + Family record %d -> %s' % (pid, new, len(users), users, fid, dst)); return 0

if __name__ == '__main__': sys.exit(main(sys.argv[1:]) if len(sys.argv) == 5 else print(__doc__) or 2)
