#!/usr/bin/env python3
"""rfa_set_driving_param.py IN.rfa OUT.rfa EXTRUSION_EID NEW_VALUE [TYPE_NAME]   (LAB TOOL, not wired into any product path)

Changes the family parameter that DRIVES an extrusion's end offset (the extrusion's R record holds one ParamIdPair), the way Revit does when the
parameter value is set through FamilyManager (Revit 2024 twins pd_0..2, c6x-opusfams 2026-12-02 item 44): only 5 records change, none added or removed:
  Family record: the parameter value stored twice (two unaligned doubles equal to the old value) + record stamp;
  ExtrusionElem: the same end-offset edit as rfa_set_extrusion_end (Z item, header, R value, Z state byte by zstate_model);
  three neighbour records only get the previous-record-size prefix of Revit's own re-ordering (layout, not content; our in-place write keeps the order).
Multi-type families (Revit 2024 twins mt_a/mt_b/mt_c, item 47): the Family record holds the CURRENT type's FamilyParams and a FamilyTypeTable
(m_idx = current type, m_pairs = (name, FamilyParams) per type). Setting the parameter changes the NamedParam.m_value of this parameter id in the current
FamilyParams and in m_pairs[m_idx] only; other types keep their values even when equal (mt_b). The slots are located by field structure, not by value.
Refuses unless: exactly one ParamIdPair on the extrusion, exactly two doubles equal to the old value in the Family record and none elsewhere outside
the extrusion, and every rfa_set_extrusion_end guard passes."""
import sys, os, struct, json, subprocess
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rvtballet import segedit as SE
import rfa_set_extrusion_end as EXT


BLANK_MIRROR_YEARS = {'2021', '2022', '2023', '2024', '2025', '2026'}      # years where Revit twins prove the blank-named type entry mirrors every type edit (dq<year>_b/mb/mc)
DP_YEARS = {'2021', '2022', '2023', '2024', '2025', '2026'}      # Revit FamilyManager.Set twins equal + VM judge1 (2024 item 44-50; others item 51, 12/12). 2020: Revit also rewrites other sketches + Family fields on the Autodesk-sample base (twin differs): refused


def wmode(yr): return 'fit' if int(yr) >= 2024 else 'auto'      # as rfa_set_extrusion_end: pre-2024 segedit allows only the shift layout


END_PROP = {8: bytes.fromhex('b7b6f0ffffffffff'), 4: bytes.fromhex('b7b6f0ff')}      # ParamIdPair.m_elemPropId of Extrusion End (Revit 2024 fixture; 4-byte form assumed for W4, unmeasured)


def type_value_slots(s, fid, pid_bytes, names=None, yr=None):
    """record-relative offsets of the 8-byte NamedParam.m_value of parameter pid in (current FamilyParams, FamilyTypeTable.m_pairs[m_idx]) of Family fid,
    or None when the record holds no type table for pid. Raises SE.Refused on any structure outside the measured one (formula, string value, ambiguity)."""
    i, r, log, q = s.trace(fid); f = lambda l: s.J.get(l[2], l[3] - l[2])
    idx = [l for l in log if l[1] == 'FamilyTypeTable.m_idx']
    if not idx or not any(l[1] == 'NamedParam.m_paramId' and f(l) == pid_bytes for l in log): return None      # no table, or a table without this parameter (other families)
    if len(idx) != 1 or idx[0][3] - idx[0][2] != 4: raise SE.Refused('Family %d: %d FamilyTypeTable.m_idx fields (expected 1)' % (fid, len(idx)))
    cur_t = struct.unpack('<i', f(idx[0]))[0]; ix = idx[0][2]
    # c6x-opusfams 2026-12-02 (item 52, severity 1 for this lab tool): formulas reference parameters BY NAME, so the id-based owner scan cannot see them.
    # Revit 2024 twin g_b: Dbl = ExtH * 2 follows ExtH (3.4 -> 6.0); the tool accepted g_a and left Dbl stale. Refuse any family whose parameters hold a formula.
    fx_ = [l for l in log if l[1] == 'NamedParam.m_oExpression' and f(l) != b'\0' * (l[3] - l[2])]
    if fx_: raise SE.Refused('Family %d: %d parameter entries hold a formula (formulas reference parameters by name; dependent values are not re-evaluated by this tool)' % (fid, len(fx_)))
    cur = [l for l in log if l[1] == 'FamilyParams.m_params' and l[3] <= ix]      # the current type's params come right before the table
    pairs = [l for l in log if l[1] == 'FamilyTypePair.params' and l[2] > ix]
    if len(cur) != 1: raise SE.Refused('Family %d: %d current FamilyParams before the type table (expected 1)' % (fid, len(cur)))
    if not 0 <= cur_t < len(pairs): raise SE.Refused('Family %d: current type index %d outside %d type pairs' % (fid, cur_t, len(pairs)))
    def slot(span):
        a, b = span[2], span[3]; np_ = [l for l in log if a <= l[2] < b and l[1].startswith('NamedParam.')]
        hits = [k for k, l in enumerate(np_) if l[1] == 'NamedParam.m_paramId' and f(l) == pid_bytes]
        if len(hits) != 1: raise SE.Refused('Family %d: parameter appears %d times in one FamilyParams (expected 1)' % (fid, len(hits)))
        k = hits[0]; prev = [l for l in np_[:k] if l[1] in ('NamedParam.m_str', 'NamedParam.m_oExpression', 'NamedParam.m_value', 'NamedParam.m_elemId')][-4:]
        if [l[1] for l in prev] != ['NamedParam.m_str', 'NamedParam.m_oExpression', 'NamedParam.m_value', 'NamedParam.m_elemId'] or prev[2][3] - prev[2][2] != 8:
            raise SE.Refused('Family %d: unmeasured NamedParam layout for the parameter' % fid)
        if f(prev[0]) != b'\0' * 4 or f(prev[1]) != b'\0' * 4: raise SE.Refused('Family %d: the parameter has a formula or string value in a type (not measured)' % fid)
        return prev[2][2] - i
    nm = {}; order = []; mirror = []      # {type name: slot}; names decoded from FamilyTypePair.name (u32 length + UTF-16LE), which precedes its params
    for pl in pairs:
        nl = [l for l in log if l[1] == 'FamilyTypePair.name' and l[3] <= pl[2]][-1]; raw = s.J.get(nl[2], 4 + 2 * 256); n = struct.unpack_from('<I', raw)[0]
        t = raw[4:4 + 2 * n].decode('utf-16-le'); order.append(t)
        # c6x-opusfams 2026-12-02 (items 59/61): a blank-named entry (' ') is in 64% of real 2021-2026 type tables and in every Autodesk sample family. Revit
        # writes it with the value of EVERY type edit (2024 twins dq2024_b/mb/mc on the stripped sample: current edit -> current params + current pair + ' ';
        # T2 edit -> T2 + ' '); Revit 2020 wrote only ' ' and read T2 back as the new value. Mirror it in years proven by twins, refuse elsewhere.
        if not t.strip():
            if str(yr) not in BLANK_MIRROR_YEARS: raise SE.Refused('Family %d: type table holds a blank type name; Revit mirrors every type edit into it, proven only in %s' % (fid, '/'.join(sorted(BLANK_MIRROR_YEARS))))
            mirror.append(slot(pl)); continue
        if t in nm: raise SE.Refused('Family %d: duplicate type name %r' % (fid, t))
        nm[t] = slot(pl)
    if len(mirror) > 1: raise SE.Refused('Family %d: %d blank-named type entries (measured: at most 1)' % (fid, len(mirror)))
    if names is not None: return slot(cur[0]), nm, order[cur_t], mirror
    return tuple(sorted({slot(cur[0]), slot(pairs[cur_t])})), mirror


def family_ids(path):
    r = subprocess.run([sys.executable, '-m', 'rvtballet.cli', 'query', 'collect', os.path.abspath(path), '--class', 'Family', '--json'], capture_output=True, text=True, timeout=600,
                       cwd=os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'), env=dict(os.environ, RVT_CORE_NOCACHE='1'))
    return [e['id'] for e in json.loads(r.stdout or '[]')]


def main(a):
    try: src, dst, eid, new = a[0], a[1], int(a[2]), float(a[3]); tname = a[4] if len(a) > 4 else None
    except (ValueError, IndexError) as e: print('refused: bad arguments (%s)' % e); return 2
    try:
        if str(SE.file_version(src)) not in DP_YEARS: raise SE.Refused('Revit year %s: driving-parameter edits measured (Revit twins + VM judge) on Revit %s only' % (SE.file_version(src), '/'.join(sorted(DP_YEARS))))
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
        EXT.prime_id_occurrences(s0); occ = SE.occurrences(s0.sp, [pid_bytes])[pid_bytes]; owners = set()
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
        if tname is not None:      # Revit 2024 twin mt_c: setting a NON-current type changes only that type's m_pairs slot (+ stamp); geometry keeps the current type
            cand = [(f, type_value_slots(s, f, pid_bytes, names=True, yr=yr)) for f in fams]; cand = [c for c in cand if c[1] is not None]
            if len(cand) != 1: raise SE.Refused('%d Family records hold a type table for parameter %d (expected exactly 1)' % (len(cand), pid))
            fid, (cs, nm, curname, mirror) = cand[0]
            if tname not in nm: raise SE.Refused('no type named %r (types: %s)' % (tname, sorted(nm)))
            if tname != curname:
                fi, fr, flog, fq = s.trace(fid); k = nm[tname]
                if abs(struct.unpack('<d', s.J.get(fi + k, 8))[0] - new) < 1e-12: raise SE.Refused('type %r already holds %r' % (tname, new))
                s._modify(fi, fq, fr, [(fi + x, 8, struct.pack('<d', new)) for x in sorted({k, *mirror})], 'type table value'); s.write(dst, mode=wmode(yr))
                print('ok: parameter %d of non-current type %r -> %r (geometry unchanged, current type %r) -> %s' % (pid, tname, new, curname, dst)); return 0
        for u in users: olds.append(EXT.patch_end(s, u, new, yr, _allow_assoc=True)[0])
        if max(olds) - min(olds) > 1e-12: raise SE.Refused('the driven extrusions hold different end offsets %s (expected the parameter value in each)' % olds)
        old = olds[0]; cand = []
        for f in fams:      # the family document's own Family record holds the type table with this parameter; other Family records must not
            sl = type_value_slots(s, f, pid_bytes, yr=yr)
            if sl is not None: cand.append((f, sl))
        if len(cand) != 1: raise SE.Refused('%d Family records hold a type table for parameter %d (expected exactly 1)' % (len(cand), pid))
        fid, (hits, mirror) = cand[0]; fi, fr, flog, fq = s.trace(fid); rec = s.J.get(fi, fq - fi)
        if any(abs(struct.unpack_from('<d', rec, k)[0] - old) > 1e-12 for k in hits): raise SE.Refused('current type value %s differs from the driven end offset %r' % ([struct.unpack_from('<d', rec, k)[0] for k in hits], old))
        s._modify(fi, fq, fr, [(fi + k, 8, struct.pack('<d', new)) for k in sorted({*hits, *mirror})], 'driving family parameter value')
        s.write(dst, mode=wmode(yr))
    except SE.Refused as e: print('refused:', e); return 2
    except Exception as e: print('refused: %s: %s' % (type(e).__name__, str(e)[:100])); return 2
    print('ok: parameter %d -> %r, %d extrusion(s) %s + Family record %d -> %s' % (pid, new, len(users), users, fid, dst)); return 0

if __name__ == '__main__': sys.exit(main(sys.argv[1:]) if len(sys.argv) in (5, 6) else print(__doc__) or 2)
