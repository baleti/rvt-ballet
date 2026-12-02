#!/usr/bin/env python3
"""rfa_move_blend_z.py IN.rfa OUT.rfa EID NEW_BOTTOM NEW_TOP   (LAB TOOL, not wired into any product path)

Moves a family Blend vertically (BottomOffset and TopOffset change by the same amount, i.e. a rigid Z shift) by patching the
blend's Z item, element header and R record the way Revit-made pairs showed (c6x-opusfams 2026-11-26, Revit 2024, Generic Model
template, two rectangular profile pairs fm2024_p1/p2: Bottom 0.4 -> 2.0, Top 1.7 -> 3.3 set by the Revit API):
  Z item (3060 B): 10 slots hold the bottom/top offsets (48 b, 72 t, 96 b, 120 t, 2134 t, 2308/2482/2656/2830/3004 b); Revit writes
  the exact new values there (old slot 1.7000000000000002 -> 3.3), and sets bit 0x08 of byte 159; nothing else changes for a
  profile pair whose top is centred over its base (p2: Z item byte-equal). An off-centre pair (p1) also gets 1-ulp recomputations
  of 6 derived lengths and 2 normal components (0.9999999999999996 -> 1.0) that this tool does NOT reproduce.
  Header: one double each for bottom and top. R record: one ParamValueDouble each (what the API reads back), record stamp.
A TopOffset-only change is NOT a rigid shift (39 runs of derived geometry change, ledger 2026-11-25): refused here.
Refuses (rc 2, nothing written) whenever the measured layout does not hold."""
import sys, os, struct, zlib
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtballet import segedit as SE

YEARS = {'2020', '2021', '2022', '2023', '2024', '2025', '2026'}      # 2025/2026 added 2026-11-26: Revit-made 2025/2026 pairs fm202x_p1/p2 show the same 3060-byte Z layout and slots
# per id width: Z item length, bottom slots, top slots, flag byte (bit 0x08; the 4 bytes 7..4 before it measured ffffffff in every pair; the byte 3 before is 00 or 01)
LAYOUTS = {8: dict(zlen=3060, bot=(48, 96, 2308, 2482, 2656, 2830, 3004), top=(72, 120, 2134), flag=159, hlen=237, hbot=104, htop=128, rpv=(184, 200)),      # 2024/2025/2026 pairs
           4: dict(zlen=2924, bot=(44, 92, 2188, 2358, 2528, 2698, 2868), top=(68, 116, 2018), flag=139, hlen=173, hbot=76, htop=100, rpv=(132, 144))}       # 2023 pairs (4-byte ids: 4 bytes earlier, 116 B less before the vertex block)
ZLEN, BOT_SLOTS, TOP_SLOTS, FLAG_AT = LAYOUTS[8]['zlen'], LAYOUTS[8]['bot'], LAYOUTS[8]['top'], LAYOUTS[8]['flag']
FLAG_BIT, FLAG_CTX = 0x08, bytes.fromhex('ffffffff')
TOL = 1e-9


def _d(b, o): return struct.unpack_from('<d', b, o)[0]


def patch_body(body, zb, zt, nb, nt, W=8, zstate=None):
    Lz = LAYOUTS[W]; F = Lz['flag']
    if len(body) != Lz['zlen']: raise SE.Refused('Z item is %d bytes: the slot layout was measured only on the %d-byte Z item of a rectangle-profile blend' % (len(body), Lz['zlen']))
    if body[F - 7:F - 3] != FLAG_CTX: raise SE.Refused('flag context at %d is %s, expected %s' % (F - 7, body[F - 7:F - 3].hex(), FLAG_CTX.hex()))
    out = bytearray(body)
    for slots, old, new in ((Lz['bot'], zb, nb), (Lz['top'], zt, nt)):
        for o in slots:
            if abs(_d(body, o) - old) > TOL: raise SE.Refused('Z slot %d holds %r, expected %r' % (o, _d(body, o), old))
            struct.pack_into('<d', out, o, new if o == Lz['top'][2] or new is nb else nb + (zt - zb))      # derived top slots = new bottom + old depth in float (z0 pair: 1.6 + 1.3 = 2.9000000000000004, as Revit); the last top slot holds the exact API value
    if zstate is None: raise SE.Refused('no Z state byte given (zstate_model)')
    out[F] = zstate      # c6x-opusfams 2026-12-02: Z state byte by rfa_set_extrusion_end.zstate_model (48/48 Revit-made blend files; OPUS-FAMS 40)
    return bytes(out)


def main(a):
    try: src, dst, eid, nb, nt = a[0], a[1], int(a[2]), float(a[3]), float(a[4])
    except (ValueError, IndexError) as e: print('refused: bad arguments (%s)' % e); return 2
    for v in (nb, nt):
        if not (-1e4 < v < 1e4): print('refused: offset %r is not a finite value within +-1e4 ft' % v); return 2
    if os.path.exists(dst): print('refused: output exists'); return 2
    try:
        yr = SE.file_version(src)
        if str(yr) not in YEARS: raise SE.Refused('Revit year %r: the blend layout was measured on Revit %s files only' % (yr, '/'.join(sorted(YEARS))))
        s = SE.Session(src); T = s.template(eid); W = s.ctx.W
        if T['cls'] != 'BlendElem': raise SE.Refused('element %d is %s, not BlendElem' % (eid, T['cls']))
        # c6x-opusfams 2026-12-02 (item 57): Revit 2024 fixture ba_a (BTop drives the blend top) was refused only by the header-size layout guard. Refuse
        # parameter-associated blends explicitly: Revit re-derives driven offsets on regeneration (as rfa_set_extrusion_end / _start).
        _i, _r, _log, _q = s.trace(eid)
        if any(l[1].startswith('ParamIdPair.') for l in _log): raise SE.Refused('the blend has parameters associated with family parameters (ParamIdPair): Revit re-derives driven values on regeneration')
        if W not in LAYOUTS: raise SE.Refused('id width %d: no measured layout' % W)
        Lz = LAYOUTS[W]
        zk = T['_zk']; L = struct.unpack('<I', s.J.get(zk + W + 4, 4))[0]; body = s.J.get(zk + W + 8, L)
        if zlib.adler32(body) & 0xffffffff != struct.unpack('<I', s.J.get(zk + W, 4))[0]: raise SE.Refused('Z stamp does not match its body')
        if len(body) != Lz['zlen']: raise SE.Refused('Z item is %d bytes, measured layout is %d' % (len(body), Lz['zlen']))
        zb, zt = _d(body, Lz['bot'][0]), _d(body, Lz['top'][2])
        if not zt - zb > TOL: raise SE.Refused('top %r not above bottom %r' % (zt, zb))
        if abs((nt - nb) - (zt - zb)) > TOL: raise SE.Refused('not a rigid vertical move: new depth %r vs old %r (a depth change regenerates derived geometry)' % (nt - nb, zt - zb))
        if abs(nb - zb) < 1e-12: raise SE.Refused('new bottom equals the current one: nothing to change')
        # c6x-opusfams 2026-11-26 (item 31): the Z flag byte (FLAG_AT) is NOT a constant 'moved' bit. Every Revit-made pair that sets 0x08 moved UP by more than the depth
        # from a bottom >= 0 (0.4 -> 2.0, 0.0 -> 1.6; 2020-2026); Revit 2024 pairs with a smaller move write 0x00 (bottom -0.328 -> 0.172) or 0x04 (-0.328 -> -1.0), so
        # outside that class our output would differ from Revit's in a flag of unknown meaning: refuse
        # item 32 (Revit 2024 boundary pairs): the flag is a function of the final STATE, not of the move: 0x04 iff bottom + top < 0 (n07/n06), but 0x08 is NOT 'bottom >= depth'
        # (1.35/2.65 -> 0x00, 1.6/2.9, 1.7/3.0, 2.0/3.3 -> 0x08, all depth 1.3; rule unknown). The tool always writes 0x08, so only the measured 0x08 region is admitted:
        # source bottom >= 0 with flag clear, depth 1.3, new bottom in [1.6, 2.0] (every VM-proven pair: 0.4 -> 2.0 and 0.0 -> 1.6, 2020-2026)
        # 2026-12-02 (OPUS-FAMS 40): the flag byte is the extrusion/blend Z state byte, a loose-grid cell of [bottom, top] (zstate_model; 48/48 Revit-made blend files
        # 2020-2024 agree). Replaces the measured-class guard (depth 1.3, new bottom 1.6..2.0): the model must be defined for source and result and reproduce the source byte.
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import rfa_set_extrusion_end as XT
        zs0, zs1 = XT.zstate_model(zb, zt), XT.zstate_model(nb, nt)
        rc_ = XT.referrer_classes(s, eid)      # 2026-12-02 item 45: constraints (locked Alignment records etc.) are re-applied by Revit on regeneration
        if set(rc_) - XT.REFERRER_OK: raise SE.Refused('the blend is referenced by %s (constraints such as locked alignments): Revit re-applies them on regeneration, this tool cannot' % dict(rc_))
        if zs0 is None or zs1 is None: raise SE.Refused('bottom/top %r/%r -> %r/%r: outside the measured Z state model (level-up, unmeasured cell, or near a cell edge)' % (zb, zt, nb, nt))
        if body[Lz['flag']] != zs0: raise SE.Refused('Z state byte 0x%02x does not match the model 0x%02x for the source' % (body[Lz['flag']], zs0))
        nbody = patch_body(body, zb, zt, nb, nt, W, zstate=zs1)
        i, r, log, q = s.trace(eid)
        # c6x-opusfams 2026-11-26 (item 26): header and R slots are found by POSITION (measured on all 14 Revit-made pairs + a bottom-0.0 pair),
        # then verified by value; value search alone cannot locate a 0.0 bottom (the header holds 20-47 zero doubles)
        pv = [l for l in log if l[1] == 'ParamValueDouble.m_value' and l[3] - l[2] == 8]
        if len(pv) != 2 or [l[2] - i for l in pv] != list(Lz['rpv']): raise SE.Refused('R record ParamValueDouble slots at %s, measured layout %s' % ([l[2] - i for l in pv], list(Lz['rpv'])))
        rt, rb = [pv[0]], [pv[1]]      # Revit order: top (Second End) first, bottom (First End) second
        if abs(_d(s.J.get(rb[0][2], 8), 0) - zb) > TOL or abs(_d(s.J.get(rt[0][2], 8), 0) - zt) > TOL: raise SE.Refused('R record offsets do not match the Z item (bottom %r, top %r)' % (zb, zt))
        hdr = T['hdr']
        if len(hdr) != Lz['hlen']: raise SE.Refused('element header is %d bytes, measured layout is %d' % (len(hdr), Lz['hlen']))
        hb, ht = [Lz['hbot']], [Lz['htop']]
        if abs(_d(hdr, hb[0]) - zb) > TOL or abs(_d(hdr, ht[0]) - zt) > TOL: raise SE.Refused('element header slots %d/%d hold %r/%r, expected bottom %r / top %r' % (hb[0], ht[0], _d(hdr, hb[0]), _d(hdr, ht[0]), zb, zt))
        s._spans(zk + W + 8, body, nbody, 'blend z')
        s._replace(zk + W, 4, struct.pack('<I', zlib.adler32(nbody) & 0xffffffff), 'z stamp')
        s._replace(T['_hk'] + hb[0], 8, struct.pack('<d', nb), 'header bottom')
        s._replace(T['_hk'] + ht[0], 8, struct.pack('<d', nb + (zt - zb)), 'header top')      # header top = new bottom + old depth (Revit-made z0 pair)
        s._modify(i, q, r, [(rb[0][2], 8, struct.pack('<d', nb)), (rt[0][2], 8, struct.pack('<d', nt))], 'R offsets')
        s.write(dst, mode='fit' if int(yr) >= 2024 else 'auto')      # pre-2024: as rfa_set_extrusion_end (fit outputs failed to open in Revit 2020)
    except SE.Refused as e:
        print('refused:', e); return 2
    except Exception as e:
        print('refused: input could not be read (%s: %s)' % (type(e).__name__, str(e)[:80])); return 2
    print('ok: blend %d bottom %r -> %r, top %r -> %r -> %s' % (eid, zb, nb, zt, nt, dst)); return 0


if __name__ == '__main__': sys.exit(main(sys.argv[1:]) if len(sys.argv) == 6 else print(__doc__) or 2)
