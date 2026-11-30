"""c6x-rvtwrite item 8: EXPERIMENTAL TextNote ADD on a Revit-saved 2024 project: record cloned from a Revit-made TextNote (TEMPLATE_FILE/ID), new id, position, text; Latest needs NO change (Revit's own add leaves Global/Latest byte identical). usage: rvt_add_text_gen.py BASE TEMPLATE_FILE TEMPLATE_ID X Y TEXT OUT. Judge in the Revit VM."""
import sys, os, struct
WL = os.path.expanduser('~/rvt-research/write-lab'); sys.path[:0] = [WL, os.path.expanduser('~/rvt-research')]; os.environ['RVT_GEOM'] = '1'
import re as _re
import rvtgen, genlib, genlib2
from genlib2 import rep, setphase, restamp
def make_textnote(g,T,nid,x,y,text,width_per_char=0.121751968503937/18,z=0.0):
    """clone a Revit-made TextNote (house_base 301590) with new id, position and text (BMP chars; rich-text stream rewritten)."""
    if not (text.isascii() and text.isprintable() and not any(c in text for c in '{}\\')): raise SystemExit('REFUSED: text must be printable ASCII without braces or backslash (RTF escaping of other characters is not witnessed in Revit); nothing written')
    W=8; L={n:(o,e) for n,o,e,_ in T['log']}; idb=nid.to_bytes(W,'little'); r=bytes(T['rec'])
    f0,f1=L['TextElement.m_arrTextFragments']; rt0,rt1=L['RtfData.m_arrRtfStream']
    old=r[f0:f1]
    if struct.unpack_from('<I',old,0)[0]!=1: raise SystemExit('REFUSED: template TextNote has %d text fragments (only single-fragment templates are witnessed); pick another template; nothing written' % struct.unpack_from('<I',old,0)[0])      # c4x-opusadds 2026-11-24: was a raw AssertionError on Snowdon 2026 HVAC/Structural/Plumbing
    n=len(text); u=text.encode('utf-16-le')
    frag=struct.pack('<I',1)+struct.pack('<I',n)+u+struct.pack('<I',n)+old[len(old)-12:]        # count, len, utf16, nLengthInRichEditCtrl, mask/effects/numbering
    rtf=r[rt0+4:rt1]; i=_re.search(rb'\\fs\d+ ',rtf).end(); j=rtf.index(b'\\par',i)
    rtf=rtf[:i]+text.encode('cp1252',errors='replace').replace(b'\\',b'\\\\')+rtf[j:]
    body=r[:f0]+frag+r[f1:rt0]+struct.pack('<I',len(rtf))+rtf+r[rt1:]
    rec=bytearray(body); dfrag=len(frag)-(f1-f0)
    def sh(nm): return L[nm][0]+(dfrag if L[nm][0]>=f1 else 0)       # fields between the fragment and the rtf stream only shift by the fragment growth
    rec[4:12]=idb; rec[L['Element.m_id'][0]:L['Element.m_id'][1]]=idb
    struct.pack_into('<3d',rec,sh('TextElement.m_orig'),x,y,z)
    w=width_per_char*n
    for nm in ('TextElement.m_lineWidth','TextElement.m_maxWidth','TextElement.m_trueWidth'): struct.pack_into('<d',rec,sh(nm),w)
    hdr=bytearray(T['hdr']); hdr[0:W]=idb
    # c4x-opusadds 2026-11-24: Revit 2026 lists the note ITSELF in its header's ElementParents.m_deletion (witness on Snowdon HVAC 2026: [32,
    # 10352, 1545680]); the clone kept the template id there (parents check: 'deletion parent 1545680 does not exist'), so remap every copy
    # (count on the template's own header: when the base's next id equals the witness id, e.g. Snowdon Structural 2026 1037167, nid == tid)
    _tb=T['tid'].to_bytes(W,'little')
    if bytes(T['hdr']).count(_tb)>2: raise SystemExit('REFUSED: template id occurs %d times in its header (expected id + self deletion parent); nothing written' % bytes(T['hdr']).count(_tb))
    hdr=bytearray(bytes(hdr).replace(_tb,idb))
    hl={a:(b,c) for a,b,c,_ in T['hlog']}
    item=bytearray(T['item']); rep(item,T['tid'].to_bytes(W,'little'),idb)
    rec=bytearray(g.stamp(bytes(rec))); setphase(hdr); setphase(rec); rec=g.stamp(bytes(rec)); setphase(item); item=restamp(bytes(item),W)
    return bytes(hdr),bytes(rec),bytes(item)

base, tf, tid, x, y, text, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), float(sys.argv[4]), float(sys.argv[5]), sys.argv[6], sys.argv[7]
import math as _m      # c4x-opusadds 2026-11-30 (queue 123): NaN/inf/far values were parsed with float() and used unchecked (NaN also passes 'abs(a - b) > tol' tests)
if not all(_m.isfinite(v) and abs(v) <= 105600 for v in (x, y)): raise SystemExit('REFUSED: text position must be finite and within 20 miles (105600 ft) of the origin; nothing written')
if not text.strip(): raise SystemExit('REFUSED: blank text note (zero-width note; Revit deletes or rejects it); nothing written')      # c4x-opusadds 2026-11-24: '' and '   ' passed the printable-ASCII check
import rvt_layout_guard as _lg0; _lg0.require_year(base, ('2024', '2025', '2026'), 'text ADD')
g = rvtgen.Gen(base); T = rvtgen.Gen(tf).template(tid); g.itag = T['item'][8 + 8:8 + 10]
import rvt_layout_guard, rvt_geometry as _G
rvt_layout_guard.same_year(base, tf)
try: rvt_layout_guard.check(_G.file_geometry_index(base), _G.file_geometry_index(tf), tid, [T['rec'], T['hdr']])
except AssertionError as e: raise SystemExit('REFUSED: %s; use a template TextNote made by Revit in this same file; nothing written' % (e.args[0][0] if e.args and isinstance(e.args[0], tuple) else e,))      # c4x-opusadds 2026-11-24: was a raw AssertionError
et = g._et(); n = struct.unpack_from('<I', et, 2)[0]
best = max(range(n), key=lambda k: (struct.unpack_from('<I', et, 6 + 40 * k + 12)[0], struct.unpack_from('<I', et, 6 + 40 * k + 8)[0]))
ea, eb, _ = struct.unpack_from('<3I', et, 6 + 40 * best + 8); tr = (ea, eb, eb)
if str(_lg0.year_of(base)) == '2026':
    # c4x-opusadds 2026-11-24: Revit 2026 silently drops new rows whose f0 != f1 (level ADD b35/b45) or whose f0 is not the partition's newest
    # creation episode (grid ADD Facades b63); only rows equal to that episode are VM-proven, so anything else refuses
    if ea != eb: raise SystemExit('REFUSED: 2026 ElemTable pick (%d,%d) has f0 != f1 (Revit 2026 drops such rows); nothing written' % (ea, eb))
    _cf = g.best_triple(own_partition=True, by_created=True)[0]
    if ea != _cf: raise SystemExit('REFUSED: 2026 ElemTable pick f0 %d is not the newest creation episode %d (Revit 2026 dropped such rows); nothing written' % (ea, _cf))
if str(_lg0.year_of(base)) == '2025' and len(g.e.m.parts) > 1:
    # c4x-opusadds 2026-11-25 (VM b72, ESCAPE): vendor Snowdon HVAC/Structural 2025 (2 partitions) with the global pick (1101,1101) inserted into
    # Partitions/23 whose newest creation episode is 1099: Revit 2025 opened clean and SILENTLY DROPPED the note. Same rule as 2026: refuse unless
    # the pick equals the target partition's newest creation episode
    _cf = g.best_triple(own_partition=True, by_created=True)[0]
    # VM b75: the same notes with the row (cf, cf, cf), cf = that partition's newest creation episode, open clean with the note present and
    # its position exact (HVAC 1099, Structural 1056, Plumbing 1207): use that row
    if ea != _cf or ea != eb: print('2025: pick (%d,%d) -> newest creation episode %d of %s' % (ea, eb, _cf, g.pn)); ea = eb = _cf; tr = (_cf, _cf, _cf)
nid = g.nextid; g.nextid += 1
import rvt_layout_guard as _lgp; _pr = _lgp.phase_swap_refusal([T['hdr'], T['rec'], T['item']], lambda i: (g.template(i)['cls'] if i in g.e.m.ids else None), W=g.W)
if _pr: raise SystemExit(_pr)      # c4x-opusadds 2026-11-29 (queue 60): genlib setphase would rewrite a foreign id 7019
hd, rec, it = make_textnote(g, T, nid, x, y, text)
g.new.append((hd, rec, it, nid)); g.rows.append(genlib._row(g, T, nid, 8, tr)); g.edits = []
import rvt_layout_guard; rvt_layout_guard.atomic_commit(g, out, base); print('wrote', out, 'TextNote id', nid)
