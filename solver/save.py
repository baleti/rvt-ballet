"""solver.save (lane core, c3x-opussolvercore): the SAVE composer. Writes the file Revit would write for a save of BASE, given the intent.
LAB: not wired into any product path. Outputs are UNVERIFIED until the Revit VM strict judge.

python3 -m solver.save noop BASE OUT [--shape saveas|inplace]

Intent 'noop' (no committed transaction; rules in solver/rules/core.py, PATTERNS OPUS-SOLVER core 1):
  Global/DocumentIncrementTable  core.dit_resave (newest record superseded, save+1, counters per core.dit_c6, epA/epB kept)
  Global/History                 unchanged (stored bytes kept: never re-store an unchanged Global stream, WRITER-GOAL layer 1)
  BasicFileInfo                  core.bfi (fresh document GUIDs, save count +1, decimal texts, digit carry)
  Contents                       core.contents (+c6, u32 episode word with carry)
  ProjectInformation             core.projinfo (same xml, <updated> = now; zip member renamed like Revit's temp path)
  Partitions                     shape saveas: the single partition stream renamed N -> N+1 (Revit Save As, 443 pairs); multi-partition
                                 Save As = merge (not implemented: REFUSE). shape inplace: names kept.
Encoding of a changed Global stream: gzip member = upbuild.gz_revit (level 3, Revit flush tail; byte-exact vs Revit 2021-2023, VM-accepted
2024/2026 fr runs), last ECC page = pagerule.revit_last_page (Revit's own size on ~99 percent of Global pages; min-size pages crashed Revit 2025/2026).
Every refusal raises Refuse(reason); nothing is written then.
"""
import io, os, re, struct, sys, time, uuid, zipfile, datetime
from .container import Container
from .rules import core as R

_UP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools', 'rvt_upgrade_lab')
if _UP not in sys.path: sys.path.insert(0, _UP)


class Refuse(Exception):
    pass


def encode_global(data, new_raw, name, year=None):
    """re-store a gzip-framed Global stream with NEW inflated content (stored header bytes before the member kept)"""
    import rvtw, ecc
    from upbuild import gz_revit, NOPARTIAL
    from pagerule import revit_last_page
    st = rvtw.Stream(data); P = bytes(st.payload); i = P.find(rvtw.GZ)
    raw, end = rvtw.read_member(P, i)
    if P.find(rvtw.GZ, end) >= 0: raise Refuse('%s holds more than one gzip member' % name)
    payload = P[:i] + (R.revit_member(bytes(new_raw), year, name) if year else gz_revit(bytes(new_raw), partial=name not in NOPARTIAL))      # core.gz_member
    r = len(payload) % rvtw.PAGE_PAYLOAD
    if not r: return st.build(payload, N_last=None, keep_spare=False)
    N = revit_last_page(r)
    out = st.build(payload + b'\0' * (ecc.data_capacity(N) - r), N_last=N, keep_spare=False)
    chk = rvtw.Stream(out); Q = bytes(chk.payload); j = Q.find(rvtw.GZ); back, _ = rvtw.read_member(Q, j)
    if bytes(back) != bytes(new_raw): raise Refuse('%s re-store does not read back' % name)
    return out


def projinfo_next(raw, when):
    """ProjectInformation for a save at `when` (UTC datetime): same xml, <updated>/<A:updated> = when; member name = Revit's temp path with a
    fresh file GUID (the temp folder GUID kept); zip date fields copied."""
    z = zipfile.ZipFile(io.BytesIO(raw)); infos = z.infolist()
    if len(infos) != 1: raise Refuse('ProjectInformation zip with %d members' % len(infos))
    zi = infos[0]; xml = z.read(zi).decode('utf-8')
    ts = when.strftime('%Y-%m-%dT%H:%M:%SZ')
    xml2, n = re.subn(r'<((?:A:)?updated)>[^<]*</(?:A:)?updated>', lambda m: '<%s>%s</%s>' % (m.group(1), ts, m.group(1)), xml)
    if n == 0: raise Refuse('ProjectInformation without <updated>')
    m = re.match(r'(.*\\)Revit[0-9a-f-]{36}(\.project\.xml)$', zi.filename)
    name = (m.group(1) + 'Revit' + str(uuid.uuid4()) + m.group(2)) if m else zi.filename
    if raw[:4] != b'PK\x03\x04': raise Refuse('ProjectInformation is not a bare zip')
    b = io.BytesIO(); w = zipfile.ZipFile(b, 'w', compression=zi.compress_type)
    nz = zipfile.ZipInfo(name, date_time=zi.date_time); nz.compress_type = zi.compress_type; nz.create_system = zi.create_system
    nz.external_attr = zi.external_attr; nz.flag_bits = zi.flag_bits & ~0x8
    w.writestr(nz, xml2.encode('utf-8')); w.close()
    out = b.getvalue()
    if R.projinfo_norm(R.projinfo_xml(out)) != R.projinfo_norm(xml): raise Refuse('ProjectInformation rebuild changed the xml')
    return out


def rename_stream(entry, new_name):
    raw = bytearray(entry.raw); nb = new_name.encode('utf-16le') + b'\0\0'
    if len(nb) > 64: raise Refuse('stream name too long')
    raw[0:64] = nb + b'\0' * (64 - len(nb)); raw[64:66] = struct.pack('<H', len(nb)); entry.raw = bytes(raw); entry.name = new_name


def noop(base_path, out_path, shape='saveas', now=None, user='User', only=None):
    """only: LAB ablation, the set of stream names to rewrite (others keep the base bytes); 'rename' in it = partition rename"""
    import cfb
    if os.path.exists(out_path): raise Refuse('output exists')
    base = Container(base_path); y = base.year()
    if y is None: raise Refuse('Revit year unknown')
    from rvtballet.segedit import worksharing
    ws = worksharing(base_path)
    if ws is None or not ws.lower().startswith('not'):
        raise Refuse('workshared file (%r): the no-op rule is not fitted on workshared saves (c4xws3 missed)' % ws)
    now = int(now or time.time()); when = datetime.datetime.fromtimestamp(now, datetime.timezone.utc)
    guids = []
    for m in R.GUIDRE.finditer(base.raw['BasicFileInfo']):
        g = m.group(0)
        if g not in guids and g != '00000000-0000-0000-0000-000000000000'.encode('utf-16le'): guids.append(g)
    fr = {'time': now, 'user': user, 'hist_guid': None}
    fr['bfi_guids'] = R.bfi_guids_for(base, fr, episode=False)      # core.bfi_guid: a no-op keeps the document GUID (= newest History episode GUID)
    changes = {}
    dit, why = R.pred_dit_full(base, fr, {'episode': False, 'layout': 'same', 'drows': 0})
    if dit is None: raise Refuse('DIT: %s' % why)
    changes['Global/DocumentIncrementTable'] = ('global', dit)
    bfi, why = R.pred_bfi(base, fr)
    if bfi is None: raise Refuse('BasicFileInfo: %s' % why)
    changes['BasicFileInfo'] = ('plain', bfi)
    ct, why = R.pred_contents_c6(base, fr)
    if ct is None: raise Refuse('Contents: %s' % why)
    changes['Contents'] = ('plain', ct)
    changes['ProjectInformation'] = ('plain', projinfo_next(base.raw['ProjectInformation'], when))
    if only is not None: changes = {k: v for k, v in changes.items() if k in only}
    c = cfb.CFB(open(base_path, 'rb').read()); S = c.streams()
    for n, (kind, v) in changes.items():
        S[n].data = encode_global(S[n].data, v, n, y) if kind == 'global' else v
    parts = base.layers()
    if only is not None and 'rename' not in only: shape = 'inplace'
    if shape == 'saveas':
        if len(parts) != 1: raise Refuse('Save As of a %d-layer file merges the layers (not implemented)' % len(parts))
        new = 'Partitions/%d' % (int(parts[0].split('/')[1]) + 1)
        if new in S: raise Refuse('%s already exists' % new)
        rename_stream(S[parts[0]], new.split('/')[1])
    elif shape != 'inplace':
        raise Refuse('unknown shape %r' % shape)
    tmp = out_path + '.tmp'
    cfb.write(c, tmp)
    verify_noop(base, Container(tmp), shape, set(changes))
    os.replace(tmp, out_path)
    return {'changed': sorted(changes), 'shape': shape, 'year': y}


def verify_noop(base, out, shape, changed):
    """out differs from base only in the declared streams (+ the rename); their decoded content is what the rules predicted; ElemTable rows and
    every partition stream byte-identical."""
    nb, no = set(base.names()), set(out.names())
    if shape == 'saveas':
        p = base.layers()[0]; q = 'Partitions/%d' % (int(p.split('/')[1]) + 1)
        if no != (nb - {p}) | {q} or out.raw[q] != base.raw[p]: raise Refuse('verify: partition rename')
    elif no != nb: raise Refuse('verify: stream set changed')
    for n in nb & no:
        if n in changed: continue
        if base.raw[n] != out.raw[n]: raise Refuse('verify: undeclared change in %s' % n)
    if out.rows() != base.rows(): raise Refuse('verify: ElemTable changed')
    for n in changed:
        if n.startswith('Global/') and out.inflated(n) is None: raise Refuse('verify: %s does not inflate' % n)


def main(argv):
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument('op', choices=['noop']); ap.add_argument('base'); ap.add_argument('out')
    ap.add_argument('--shape', default='saveas', choices=['saveas', 'inplace'])
    o = ap.parse_args(argv)
    try:
        print(noop(o.base, o.out, o.shape))
    except Refuse as e:
        print('REFUSED: %s; nothing written' % e); sys.exit(2)


if __name__ == '__main__':
    main(sys.argv[1:])
