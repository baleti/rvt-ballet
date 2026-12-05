"""solver/rules/core.py (lane core, c3x-opussolvercore): SAVE-EPISODE bookkeeping and layer rules.

Every rule predicts one stream (or one table column) of Revit's save from the BASE file, the primary edit and FREE inputs only.
Free inputs (values Revit mints, any fresh value is assumed acceptable until a VM test says otherwise): the new document/episode GUIDs, the
save time, the saving user's name and the file path text inside BasicFileInfo. Each predictor returns (predicted, info) and never reads the
witness except through free(): free() is the ONLY function allowed to look at Revit's after file, and it may only extract free inputs.

The models are the existing per-stream tools (tools/rvt_*_episode.py, c3x/c4x/c5x opusdiag lineage); this module scores them and wraps them
as rules. Status is set by solver.score_core from evidence rows, never by hand.
"""
import os, re, struct, sys, zlib
from . import Rule, register

_T = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'tools')
if _T not in sys.path: sys.path.insert(0, _T)

LANE = 'core'
GUIDRE = re.compile(rb'(?:[0-9a-f]\x00){8}-\x00(?:(?:[0-9a-f]\x00){4}-\x00){3}(?:[0-9a-f]\x00){12}')
PATHRE = re.compile(rb'(?:[A-Za-z]\x00:\x00\\\x00)(?:[^\x00]\x00){1,400}?\.\x00(?:r\x00v\x00t\x00|r\x00t\x00e\x00|r\x00f\x00a\x00|R\x00V\x00T\x00)')
U = struct.Struct('<I')


def _D():
    import rvt_dit_episode as D
    return D


# ------------------------------------------------------------------ free inputs (the only reads of the witness)
def free(base, after):
    """free values of Revit's save AFTER: episode GUID (History), BFI GUIDs (order of first appearance), DIT time of the new top record, user"""
    D = _D(); f = {}
    hb = after.inflated('Global/History'); EP = D.top_epb(base.inflated('Global/DocumentIncrementTable'))
    k = hb.find(b'\x66\x0a\x00\x00' + U.pack(EP + 1)) if hb else -1
    f['hist_guid'] = bytes(hb[k + 8:k + 24]) if k >= 0 else None      # None on a no-op save (no episode entry)
    order = []
    for m in GUIDRE.finditer(after.raw.get('BasicFileInfo', b'')):
        if m.group(0) not in order and m.group(0) != '00000000-0000-0000-0000-000000000000'.encode('utf-16le'): order.append(m.group(0))
    f['bfi_guids'] = [g.decode('utf-16le') for g in order]
    x = after.inflated('Global/DocumentIncrementTable'); recs = D._recs(x)
    nw = lambda r: D._name_words(U.unpack_from(x, r + 12)[0])
    top = max(recs, key=lambda r: (U.unpack_from(x, r + 12 + 4 * nw(r) + 4)[0], U.unpack_from(x, r + 12 + 4 * nw(r) + 16)[0]))
    f['time'] = U.unpack_from(x, top + 12 + 4 * nw(top) + 12)[0]
    n = U.unpack_from(x, top + 12)[0]; f['user'] = bytes(x[top + 16:top + 16 + 2 * n]).decode('utf-16le')
    return f


# ------------------------------------------------------------------ predictors
def ep_of(base):
    return _D().top_epb(base.inflated('Global/DocumentIncrementTable'))


def pred_history(base, fr, edit=None):
    import rvt_new_episode as N, uuid
    if fr.get('hist_guid') is None: return None, 'no episode guid in witness'
    return N.hist_next(base.inflated('Global/History'), ep_of(base), uuid.UUID(bytes_le=fr['hist_guid'])), 'hist_next +17 B'


def bfi_guids_for(base, fr, episode):
    """core.bfi_guid (c3x-opussolvercore 2026-12-05): the BasicFileInfo document GUID = the NEWEST Global/History episode GUID: unchanged on a
    no-op save (Revit pairs c1xdel_sheet251, c1xlvl), the new episode's GUID on an episode save (in Revit's after History: mark25, c4xcm4,
    c2ceh26). The all-zero GUID is kept. NOT a free input: a fresh GUID absent from History fails the product gate."""
    import uuid
    order = []
    for m in GUIDRE.finditer(base.raw['BasicFileInfo']):
        if m.group(0) not in order and m.group(0) != '00000000-0000-0000-0000-000000000000'.encode('utf-16le'): order.append(m.group(0))
    if not episode: return [g.decode('utf-16le') for g in order]
    if len(order) != 1: raise ValueError('BasicFileInfo holds %d distinct GUIDs (1 modelled)' % len(order))
    return [str(uuid.UUID(bytes_le=fr['hist_guid']))]


def pred_bfi(base, fr, edit=None):
    import rvt_bfi_episode as B
    try:
        y, _ = B.bfi_next(base.raw['BasicFileInfo'], fr['bfi_guids'])
    except AssertionError as e:
        return None, 'bfi_next: %s' % e
    return y, 'bfi_next'


def mask_paths(b):
    """BasicFileInfo with every path text (and its u32 char-count prefix) replaced by a token: the path is a free input"""
    out = bytearray(); i = 0
    for m in PATHRE.finditer(b):
        s = m.start(); pre = s - 4 if s >= 4 and U.unpack_from(b, s - 4)[0] == (m.end() - s) // 2 else s
        out += b[i:pre] + b'<PATH>'; i = m.end()
    return bytes(out + b[i:])


def pred_contents(base, fr, edit=None):
    import rvt_contents_episode as C
    try:
        return C.contents_next(base.raw['Contents'], _D().top_counters(base.inflated('Global/DocumentIncrementTable'))), 'contents_next(counters)'
    except AssertionError:
        try: return C.contents_next(base.raw['Contents']), 'contents_next(fixed offsets)'
        except AssertionError as e: return None, 'contents_next: %s' % e


def contents_view(x):
    i = x.find(b'\x1f\x8b\x08')
    return (bytes(x[:i]), zlib.decompressobj(31).decompress(x[i:])) if i >= 0 else (bytes(x), None)


def pred_dit(base, fr, edit):
    """edit: {'layout': 'same'|'newpart', 'nelem': n (new partition head count), 'drows': rows added}"""
    D = _D(); x = base.inflated('Global/DocumentIncrementTable')
    try:
        if edit['layout'] == 'newpart':
            W = base.idw()
            if W == 4: return D.dit_next_newpart(x, fr['time'], edit['nelem'], newname=fr['user'], keep=(6, 13), tail=b'\x00'), 'dit_next_newpart 4-byte'
            top_n = _top_nelem(x)
            if top_n == 0: return D.dit_next(x, fr['time'], edit['nelem'], newname=fr['user']), 'dit_next (stub superseded)'
            return D.dit_next_newpart(x, fr['time'], edit['nelem'], newname=fr['user']), 'dit_next_newpart'
        return D.dit_next(x, fr['time'], edit.get('drows', 0), newname=fr['user']), 'dit_next'
    except AssertionError as e:
        return None, 'dit: %s' % e


def _top_nelem(x):
    import rvt_new_episode as N
    return N._top_nelem(x)


def classify_rows(base, after, EP, new_version_ids):
    """ElemTable rule (core.et_triples): untouched rows keep their bytes; a NEW row = (EP, EP, EP) [third = ffffffff kept: span-arrow marker];
    a row whose element got a new record version = (a, EP, EP); everything else that changes is UNEXPLAINED (a derived 'touched' set)."""
    ra, rb = base.rows(), after.rows(); res = {'ok_same': 0, 'ok_new': 0, 'ok_edit': 0, 'bad': []}
    for i, y in rb.items():
        x = ra.get(i)
        if x is None:
            if (y.f1, y.a) == (EP, EP) and y.f2 in (EP, 0xffffffff): res['ok_new'] += 1
            else: res['bad'].append((i, 'new', None, (y.a, y.f1, y.f2)))
        elif x.raw == y.raw:
            if i in new_version_ids: res['bad'].append((i, 'edited_but_row_same', (x.a, x.f1, x.f2), None))
            else: res['ok_same'] += 1
        elif i in new_version_ids and (y.a, y.f1, y.f2) == (x.a, EP, EP) and x.raw[:4] == y.raw[:4]: res['ok_edit'] += 1
        else: res['bad'].append((i, 'touched' if i not in new_version_ids else 'edit_other', (x.a, x.f1, x.f2), (y.a, y.f1, y.f2)))
    res['removed'] = sorted(set(ra) - set(rb))
    return res


def layout_of(base, after):
    """observed partition layout change: 'rename' (single N -> N+1), 'newlayer' (all base layers kept + one N+1), 'merge' (several -> one max+1),
    'rename_top' (top layer renamed up, others kept), 'same', or 'other'"""
    a, b = base.layers(), after.layers(); num = lambda L: [int(n.split('/')[1]) for n in L]
    A, B = num(a), num(b)
    if A == B: return 'same'
    if len(A) == 1 and B == [A[0] + 1]: return 'rename'
    if B[:-1] == A and B[-1] == A[-1] + 1: return 'newlayer'
    if len(A) > 1 and B == [A[-1] + 1]: return 'merge'
    if len(A) == len(B) and A[:-1] == B[:-1] and B[-1] == A[-1] + 1: return 'rename_top'
    return 'other'


for _id, _d, _f in (('core.history', 'Global/History: count+1; after (0x0a66, EP) insert EP+1, episode GUID, 0x28 (17 B)', pred_history),
                    ('core.bfi', 'BasicFileInfo: GUIDs replaced, save count +1 (u32 after ENU, decimal text x3, digit carry)', pred_bfi),
                    ('core.contents', 'Contents: header episode byte +1, 10 counters +1 (DIT counters minus index 7)', pred_contents),
                    ('core.dit', 'DocumentIncrementTable: same-partition supersede (dit_next) or new-partition insert (dit_next_newpart)', pred_dit)):
    register(Rule(id=_id, lane=LANE, edit_class='save', derives=[_d.split(':')[0]], formula=_f, level=1, note=_d))
register(Rule(id='core.et_triples', lane=LANE, edit_class='save', derives=['Global/ElemTable'], formula=classify_rows, level=1,
              note='ElemTable: new row (EP,EP,EP), re-versioned element (a,EP,EP), others unchanged; extra touched rows = open derived set'))
register(Rule(id='core.layout', lane=LANE, edit_class='save', derives=['Partitions/*'], formula=layout_of, level=1,
              note='partition layout per save mode and year: rename / newlayer / merge / rename_top'))


# ------------------------------------------------------------------ ProjectInformation (zip of the partatom project.xml)
def projinfo_xml(raw):
    import io, zipfile
    z = zipfile.ZipFile(io.BytesIO(raw)); i = z.infolist()
    if len(i) != 1: raise ValueError('ProjectInformation zip with %d members' % len(i))
    return z.read(i[0]).decode('utf-8')


def projinfo_norm(xml):
    """free fields masked: <title> (file stem) and <updated> (save time, UTC)"""
    xml = re.sub(r'<((?:A:)?title)>[^<]*</(?:A:)?title>', r'<\1/>', xml)       # <title> stem, <A:title> file name
    return re.sub(r'<((?:A:)?updated)>[^<]*</(?:A:)?updated>', r'<\1/>', xml)  # save time (UTC)


def pred_projinfo(base, fr, edit=None):
    """core.projinfo: Revit rewrites ProjectInformation on every save with the SAME xml except title (file stem) and updated (save time);
    the zip member name is a fresh temp path (Temp\\<guid>\\Revit<guid>.project.xml). Prediction = base xml (normalised)."""
    return projinfo_norm(projinfo_xml(base.raw['ProjectInformation'])), 'same xml, title/updated free'


register(Rule(id='core.projinfo', lane=LANE, edit_class='save', derives=['ProjectInformation'], formula=pred_projinfo, level=1,
              note='ProjectInformation zip: same partatom xml; title = file stem, updated = save time, member name temp guid (free)'))


# ------------------------------------------------------------------ DIT counter index 6 (rest[6]) = preview regenerations
def dit_records(x):
    """[(offset, name_words, rest[18])] of every 'count 1' episode record (both mirrored copies)"""
    D = _D(); out = []
    for r in D._recs(x):
        nw = D._name_words(U.unpack_from(x, r + 12)[0]); out.append((r, nw, list(struct.unpack_from('<18I', x, r + 12 + 4 * nw))))
    return out


def fix_c6(pred, base, has_preview):
    """core.dit_c6 (c3x-opussolvercore 2026-12-05, witness-fit over the ~/c2x-diff single-save pairs): the first episode counter (rest[6])
    advances on a save iff the saved document carries a RevitPreview4.0 thumbnail (Revit regenerates it on save); templates and other
    preview-less files keep it. Replaces dit_next's 'counter that did not move before does not move now' heuristic for index 6."""
    x = base.inflated('Global/DocumentIncrementTable'); old = {tuple(r[2][:2]) for r in dit_records(x)}
    c6 = max(dit_records(x), key=lambda r: (r[2][1], r[2][4]))[2][6]
    y = bytearray(pred)
    for off, nw, rest in dit_records(bytes(pred)):
        if tuple(rest[:2]) in old: continue
        struct.pack_into('<I', y, off + 12 + 4 * nw + 24, c6 + (1 if has_preview else 0))
    return bytes(y)


def has_preview(c):
    return len(c.raw.get('RevitPreview4.0', b'')) > 0


register(Rule(id='core.dit_c6', lane=LANE, edit_class='save', derives=['Global/DocumentIncrementTable#rest6'], formula=fix_c6, level=1,
              note='DIT counter rest[6] +1 iff the file has a RevitPreview4.0 stream, else kept'))


def pred_contents_c6(base, fr, edit=None):
    """core.contents with core.dit_c6: the Contents counter run mirrors the new DIT top record (counters minus index 7), so its first counter
    advances only when the file has a preview. Same encoding as tools/rvt_contents_episode.contents_next (compact deflate, old slot tail kept)."""
    import rvt_contents_episode as C, rvtw
    x = bytes(base.raw['Contents']); i = x.find(b'\x1f\x8b\x08')
    if not 16 <= i <= 256: return None, 'unexpected Contents header size %d' % i      # 24 (2025/26), 91 (2021-2024), 91..100 (2020)
    raw = bytearray(zlib.decompressobj(31).decompress(x[i:]))
    counters = _D().top_counters(base.inflated('Global/DocumentIncrementTable'))
    c9 = [v for j, v in enumerate(counters[:10]) if j != 7]
    pat = struct.pack('<9I', *c9) + b'\xff\xff\xff\xff' + struct.pack('<I', counters[10]); k = bytes(raw).find(pat)
    if k < 0 or bytes(raw).find(pat, k + 1) >= 0:
        offs = list(C.OFFS); how = 'fixed offsets'
    else:
        offs = [k + 4 * j for j in range(9)] + [k + 40]; how = 'counter run'
    keep0 = not has_preview(base)
    for n, o in enumerate(offs):
        if n == 0 and keep0: continue
        struct.pack_into('<I', raw, o, struct.unpack_from('<I', raw, o)[0] + 1)
    hdr = bytearray(x[:i]); o = i - 4      # the header's LAST u32 (87 of 91, 20 of 24; 2020 headers 92/93/100 likewise); u32, not a byte: Revit carries 0xff -> 0x100 (5 Revit 2025/2026 pairs, c2ceh26 lineage)
    struct.pack_into('<I', hdr, o, struct.unpack_from('<I', hdr, o)[0] + 1)
    _up = os.path.join(_T, 'rvt_upgrade_lab')
    if _up not in sys.path: sys.path.insert(0, _up)
    gz = x[i:i + 10] + revit_member(bytes(raw), base.year(), 'Contents')[10:]      # core.gz_member: Revit's own bytes per year
    if len(gz) > len(x) - i: return None, 'Contents member does not fit the slot'
    return bytes(hdr) + gz + x[i + len(gz):], 'contents c6 (%s)' % how


# ------------------------------------------------------------------ NO-OP save (no transaction committed in the session)
def dit_resave(pred_next, base):
    """core.dit_resave (c3x-opussolvercore 2026-12-05): a save with NO committed transaction opens no episode: the newest record is superseded
    exactly as dit_next does (save+1, counters per core.dit_c6, element count += row delta) but the new record KEEPS epA/epB.
    Fit: 78 of 79 no-episode Revit pairs in ~/c2x-diff (2020/2022/2023/2024/2025/2026); the miss is a workshared file (c4xws3)."""
    x = base.inflated('Global/DocumentIncrementTable')
    top = max(dit_records(x), key=lambda q: (q[2][1], q[2][4]))[2]
    y = bytearray(pred_next)
    for off, nw, rest in dit_records(bytes(pred_next)):
        if rest[4] == top[4] + 1: struct.pack_into('<2I', y, off + 12 + 4 * nw, top[0], top[1])
    return bytes(y)


def pred_dit_full(base, fr, edit):
    """the planner's DIT: edit = {'episode': bool (a transaction was committed), 'layout': 'same'|'newpart', 'drows'|'nelem': ...}"""
    p, why = pred_dit(base, fr, edit)
    if p is None: return p, why
    p = fix_c6(p, base, has_preview(base)); why += ' +c6'
    if not edit.get('episode', True): p = dit_resave(p, base); why += ' +resave'
    return p, why


def pred_history_full(base, fr, edit):
    """core.history: +17 B episode entry when a transaction was committed; byte-identical on a no-op save (79 of 79 no-episode pairs)"""
    if not edit.get('episode', True): return base.inflated('Global/History'), 'unchanged (no episode)'
    return pred_history(base, fr)


register(Rule(id='core.dit_resave', lane=LANE, edit_class='noop', derives=['Global/DocumentIncrementTable', 'Global/History'], formula=pred_dit_full,
              level=1, note='no committed transaction: no new episode (epA/epB kept, History unchanged), save+1, counters per dit_c6'))


# ------------------------------------------------------------------ Revit's gzip member per year
def revit_member(raw, year, name):
    """core.gz_member (c3x-opussolvercore 2026-12-05, byte-exact vs Revit-written after files in ~/c2x-diff, 25 files per year):
    2024-2026: zlib level 3, NO partial flush, Z_SYNC_FLUSH, then two empty fixed blocks (02 0c 00): every Global stream and Contents
    (2024 175/175, 2025 167/175 [the misses are 8 large Global/Latest], 2026 175/175).
    2020-2023: level 3 [+ Z_PARTIAL_FLUSH for ElemTable/History/ContentDocuments], Z_SYNC_FLUSH, three empty fixed blocks (02 08 30 00)
    (upbuild.gz_revit; Latest and some History are chunked by Revit and not byte-exact). Returns the full gzip member (Revit header)."""
    co = zlib.compressobj(3, zlib.DEFLATED, -15)
    if year and year >= 2024:
        z = co.compress(raw) + co.flush(zlib.Z_SYNC_FLUSH) + b'\x02\x0c\x00'
    else:
        part = name not in ('Contents', 'Global/DocumentIncrementTable', 'Global/PartitionTable')
        z = co.compress(raw) + (co.flush(zlib.Z_PARTIAL_FLUSH) if part else b'') + co.flush(zlib.Z_SYNC_FLUSH) + b'\x02\x08\x30\x00'
    return b'\x1f\x8b\x08\x00\x00\x00\x00\x00\x00\x0b' + z + struct.pack('<II', zlib.crc32(raw) & 0xffffffff, len(raw) & 0xffffffff)


register(Rule(id='core.gz_member', lane=LANE, edit_class='encode', derives=['gzip member of Global/* and Contents'], formula=revit_member, level=1,
              note='2024+: level 3 + sync + 02 0c 00 (byte-exact 517/525); 2020-2023: gz_revit'))
