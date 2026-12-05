#!/usr/bin/env python3
"""rvt_judge1.py: the Revit-VM judgement of rvt_judge.py in ONE lane lock and ONE Revit open per file (c4x-rvteditopus, 2026-11-15).
  single:  rvt_judge1.py YEAR ORIG.rvt OUT.rvt EXPECT.json ALLOWED_IDS [WORKDIR]      (same arguments and verdict line as rvt_judge.py)
  batch:   rvt_judge1.py --batch CASES.tsv [WORKDIR]    one line per case: YEAR<TAB>ORIG<TAB>OUT<TAB>EXPECT.json<TAB>ALLOWED_IDS[<TAB>NAME]
Why: rvt_judge.py runs rvt_vm_open (lock, 2 opens), rvt_expect_check (up to 4 sessions, each its own lock) and rvt_elemhash_readback (lock, 2 opens):
4 to 6 lane-lock waits (median wait 935 s, p90 5030 s on 2026-11-14/15) and 6+ Revit opens per verdict, re-judging the same unedited original every time.
Here every file is opened ONCE by tools/rvt_judge1.cs, which performs the same checks with the same formulas (verify2 audit open + SaveAs/reopen COMPARE + BBOXNULL,
elemhash of every element and type, location/frame readback, parameter readback); the control (ORIG) result is cached by year + sha256 + guest script + ids,
so a batch of N edits of one sample costs 1 lock and N+1 opens (N when the control is cached).
Verdict rules = rvt_judge.py, plus two stricter ones: a DIALOG id or an Error/DocumentCorruption FAILURE that the output shows and the control does not is a FAIL.
Exit 0 PASS, 1 FAIL, 2 oracle produced no usable output (no verdict), 3 infrastructure (no Revit port). Autodesk samples / synthetic only; ids stay local."""
import sys, os, re, json, hashlib, time
H = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab/campaign')); sys.path.insert(0, H)
CS = os.path.join(H, 'rvt_judge1.cs')
CACHE = os.path.expanduser(os.environ.get('RVT_JUDGE1_CACHE', '~/.cache/rvt_judge1'))
RS = chr(30)

def sha(f):
    h = hashlib.sha256()
    with open(f, 'rb') as fh:
        for b in iter(lambda: fh.read(1 << 20), b''): h.update(b)
    return h.hexdigest()

def ids_for(exp, allowed=()):
    # c3x-opusdiag 2026-11-28: every declared (allowed) id is also probed by GetElement, so an ADD of an API-hidden class (in no collector) is
    # seen as present (VM cases66/67) without a hand-written 'present' expectation; capped so the guest script stays small (RVT_JUDGE1_PROBE_MAX)
    _cap = int(os.environ.get('RVT_JUDGE1_PROBE_MAX', '64')); _al = sorted(i for i in allowed if isinstance(i, int) and i > 0)
    loc = sorted({str(e['eid']) for e in exp if e['kind'] in ('move', 'rotate', 'resize', 'absent', 'at', 'present') or (e['kind'] == 'param' and e.get('type') == 'Changed')} | ({str(i) for i in _al} if len(_al) <= _cap else set()), key=int)      # c3x-opusjudge: a type change gets the location + BB readback
    par = sorted({'%d|%s' % (e['eid'], e['name']) for e in exp if e['kind'] == 'param'})
    return loc, par

def parse(txt):
    """j1 text -> dict: ok flags, dialogs, failures, eh {id: hash}, loc text, par text"""
    import rvt_expect_check as X
    r = {'raw_ok': 'RESULT ok' in txt, 'dialogs': sorted(set(re.findall(r'^DIALOG (\S+)', txt, re.M))),
         'failures': sorted(set(l for l in re.findall(r'^FAILURE (.*)$', txt, re.M) if not l.startswith('Warning'))),
         'cmp': re.search(r'COMPARE only_original=(\d+) only_resaved=(\d+)', txt), 'bboxnull': re.search(r'BBOXNULL (\d+)', txt),
         'err': (re.search(r'RESULT fail (.*)', txt) or [None, ''])[1] if 'RESULT fail' in txt else '',
         't_open': (re.search(r'T_OPEN (\d+)', txt) or [None, None])[1], 't_total': (re.search(r'T_TOTAL (\d+)', txt) or [None, None])[1]}
    r['cmp'] = r['cmp'].groups() if r['cmp'] else None; r['bboxnull'] = int(r['bboxnull'].group(1)) if r['bboxnull'] else None
    r['eh'] = {int(a): b for a, b in re.findall(r'^EH (\d+) ([0-9a-f]{8})', txt, re.M)}
    r['ed'] = {int(a): b for a, b in re.findall(r'^ED (\d+) (.*)$', txt, re.M)}
    r['ec'] = {int(a): b for a, b in re.findall(r'^EC (\d+) (\S+)$', txt, re.M)}
    r['volatile'] = {int(x) for x in re.findall(r'^VOLATILE (\d+)$', txt, re.M)}
    r['loc'] = X.parse_loc('\n'.join(l for l in txt.splitlines() if l.startswith(('RB ', 'TF '))))
    r['par'] = X.parse_par('\n'.join('RB ' + l[4:] for l in txt.splitlines() if l.startswith('RBP ')))
    r['opened'] = r['raw_ok'] and r['cmp'] == ('0', '0') and r['bboxnull'] is not None and 'CorruptModel' not in txt and not any('Repair' in d for d in r['dialogs'])
    return r

CURVE_CLASSES = {'ModelLine', 'ModelArc', 'ModelEllipse', 'ModelNurbSpline', 'ModelHermiteSpline', 'ModelCurve', 'DetailLine', 'DetailArc',
                 'DetailEllipse', 'DetailNurbSpline', 'DetailCurve', 'SymbolicCurve', 'CurveByPoints'}

def bboxnull_new_curves_ok(c, o, allowed):
    """c2x-opusadds 2026-11-26: a floor ADD (Revit 2022 rst_basic) adds 5 sketch ModelLines that have a null bounding box; Revit's own
    Floor.Create witness raises BBOXNULL 360 -> 365 exactly like ours. The count rule may accept an INCREASE only when it is fully
    explained by declared new curve elements present in the output (id allowed, absent from the control, CurveElement class).
    A decrease, or an increase larger than the new curves, stays a FAIL."""
    if c['bboxnull'] is None or o['bboxnull'] is None or o['bboxnull'] <= c['bboxnull']: return False
    newc = [i for i in allowed if i not in c['eh'] and i in o['eh'] and o['ec'].get(i, '').split('/')[0] in CURVE_CLASSES]
    return o['bboxnull'] - c['bboxnull'] <= len(newc)

def volatile_flip_ok(why):
    """The 'differing ids proven volatile on the unedited control' rescue may turn a FAIL into PASS only when the differing ids were
    the ONLY reason: 'untouched elements: N differ outside allowed, 0 undeclared missing, 0 new'. c5x-opusdiag 2026-11-22: cases30
    fp25_p31 (2025 fill-pattern ADD, element silently dropped, its id taken by the shifted load-time block) failed with '58 differ,
    0 undeclared missing, 1 new' and the rescue printed PASS for the dropped element."""
    return why.startswith('untouched') and ', 0 undeclared missing, 0 new' in why

def verdict(c, o, exp, allowed, emit=print):
    """c, o = parse() of control and output. Returns (code, why): 0 PASS, 1 FAIL, 2 no usable oracle output."""
    import rvt_expect_check as X
    if not c['raw_ok'] or not c['eh']: return 2, 'control did not produce a dump (%s): no verdict on the output' % c['err'][:120]
    if not c['opened']: return 2, 'control itself does not open clean (cmp %s bboxnull %s dialogs %s): sample not usable as a judge base' % (c['cmp'], c['bboxnull'], c['dialogs'])
    if not o['opened']: return 1, 'output open: result_ok=%s cmp=%s bboxnull=%s dialogs=%s err=%s' % (o['raw_ok'], o['cmp'], o['bboxnull'], o['dialogs'], o['err'][:160])
    if o['bboxnull'] != c['bboxnull'] and not bboxnull_new_curves_ok(c, o, allowed): return 1, 'curve elements with a null bounding box: control %s, output %s' % (c['bboxnull'], o['bboxnull'])      # relative rule: some samples (2020 rme) carry 1510 by themselves
    nd = sorted(set(o['dialogs']) - set(c['dialogs'])); nf = sorted(set(o['failures']) - set(c['failures']))
    if nd: return 1, 'output shows dialogs the control does not: %s' % nd
    if nf: return 1, 'output shows non-warning failures the control does not: %s' % [x[:80] for x in nf[:3]]
    npass, nfail = X.evaluate(exp, {'orig': c, 'out': o}, emit)
    if nfail: return 1, 'readback: %d of %d expectations fail' % (nfail, len(exp))
    a, b = c['eh'], o['eh']
    diff = {k for k in a.keys() & b.keys() if a[k] != b[k]}; only_a = set(a) - set(b); only_b = set(b) - set(a)
    vol = c.get('volatile') or set()
    if diff & vol - allowed: emit('volatile ids ignored (differ between two Revit opens of the unedited control): %s' % sorted(diff & vol - allowed)[:10])
    bad = diff - allowed - vol; bad_a = only_a - allowed
    emit('elements A %d B %d; differing %d; only-in-A %d; only-in-B %d' % (len(a), len(b), len(diff), len(only_a), len(only_b)))
    emit('differing ids outside the allowed list: %d %s' % (len(bad), sorted(bad)[:10]))
    emit('untouched elements identical in Revit view: %.4f %%' % (100.0 * (len(a.keys() & b.keys()) - len(diff)) / max(1, len(a.keys() & b.keys()))))
    # ADD that lands on an id Revit would otherwise fill with a load-time generated element (all share one hash, ids contiguous at the top): the generated block shifts up by one per add, so exactly that many extra top ids with the generic hash are not undeclared elements (judge false FAIL seen on HVAC 2024 ADD at counter id, 2026-11-15); when the clone id itself lies inside that block (deladd24, id 1716336) Revit adds up to two top generated ids per add, so the bound is 2 per shifted id (still only contiguous top ids carrying the generic generated hash)
    top = max(a); gen_h = a[top]; shifted = {k for k in allowed & diff if a[k] == gen_h and b[k] != gen_h}
    if shifted:
        extra = sorted(only_b - allowed); nxt = top + 1; ok = []
        for k in extra:
            if k == nxt and b[k] == gen_h and len(ok) < 2 * len(shifted): ok.append(k); nxt += 1
        if ok: emit('load-time generated block shifted by %d (ids %s), tolerated' % (len(ok), ok)); only_b = only_b - set(ok)
    # c6x-opusfams 2026-11-25: the control's top generic block RELOCATED as a whole past an id range the output reserves (a transplanted load .rfa
    # reserves ~800 ids; Revit 2025 vendor HVAC: control block 1544330..1544396 (67, 9 of them taken by declared adds, 58 gone) reappears as 67
    # generic ids 1545150..1545216 at the output top). Tolerated only when the two runs have the same length, every control id of the run is
    # gone or declared, and the output run lies above every control and declared id.
    _k = top
    while a.get(_k - 1) == gen_h: _k -= 1
    _cg = list(range(_k, top + 1)); _ot = max(b) if b else 0; _j = _ot
    while b.get(_j - 1) == gen_h and (_j - 1) not in a: _j -= 1
    _og = list(range(_j, _ot + 1)) if b.get(_ot) == gen_h and _ot not in a else []
    _decl = {i for i in allowed if isinstance(i, int)}
    if len(_cg) >= 3 and len(_og) == len(_cg) and _og[0] > max(set(a) | _decl) and all(k not in b or k in _decl for k in _cg) and any(k not in b for k in _cg):
        _gone = {k for k in _cg if k not in b}
        emit('load-time generated block of %d relocated to %d..%d (above a reserved id range), tolerated' % (len(_cg), _og[0], _og[-1])); only_b = only_b - set(_og); only_a = only_a - _gone; bad_a = only_a - allowed
    pre = {k[0] if isinstance(k, tuple) else k for src in (c.get('par') or {}, {k: v for k, v in (c.get('loc') or {}).items() if v is not None}) for k in src}      # c3x-opusdiag 11-28: 'RB id missing' (None) is not 'existed before'      # c5x-opusyears: ids the CONTROL's own readback found existed before the edit (types are not in the EH dump: a Width Factor edit on a text type read as a dropped ADD)
    delete_only = bool(exp) and all(isinstance(x, dict) and x.get('kind') == 'absent' for x in exp)      # c3x-opusjudge 2026-11-22: a pure DELETE case's allowed list holds every id removed from the ElemTable, incl. internal rows Revit never lists (2026 sheet/schedule/view deletes failed as 'ADD ... silently dropped' with a clean file): no ADD inference there
    added_exp = set() if delete_only else {i for i in allowed - set(a) - pre if isinstance(i, int) and i > 0}; missing_new = added_exp - set(b); only_b = only_b - allowed      # (id 0 = a case-file slip, '0' written for an empty allowed field: 8 rows on 11-22 incl. of_fl2_v2/v3; never a new element) ADD: an allowed id absent from the control is an expected new element and must be present in the output
    # c3x-opusdiag 2026-11-28 (VM cases65/66, Revit 2025 Electrical sample): some classes are API-HIDDEN (a family's TextNoteAttributes 111032 and its
    # CategoryElem/GStyleElem/FontElem subs are in no FilteredElementCollector, even in the control), so Revit's OWN Duplicate twin 'failed' this check.
    # An id the output's by-id readback (GetElement: param/location expectations) finds is present; only ids no readback sees count as dropped.
    _byid = {k[0] if isinstance(k, tuple) else k for k in list((o.get('par') or {}).keys()) + [k for k, v in (o.get('loc') or {}).items() if v is not None]}      # 'RB id missing' parses to None
    _hid = missing_new & _byid
    if _hid: emit('declared new id(s) %s are in no collector but GetElement reads them in the output: API-hidden class, present' % sorted(_hid)[:5]); missing_new = missing_new - _hid
    if missing_new: return 1, 'ADD: expected new element(s) %s missing in the Revit view of the output (silently dropped, or an API-hidden class: add a param/at expectation on the id to probe it by GetElement)' % sorted(missing_new)[:5]
    # c4x-opusadds 2026-11-25: an ADD whose new id lies INSIDE the control's load-time generated block (ids Revit makes at open, all with the
    # generic hash, not stored in the file) is not in added_exp (the control has the id). If Revit dropped the element, the block is not shifted
    # and the id still carries the generic hash in the output: no diff, false PASS (2025 vendor text ADDs b72 were caught only by a position
    # expectation). Every declared id that is generic in the control and STILL generic in the output is a dropped ADD.
    if not delete_only and sum(1 for v in a.values() if v == gen_h) >= 3:
        still = sorted(k for k in allowed if isinstance(k, int) and a.get(k) == gen_h and b.get(k) == gen_h)
        if still: return 1, 'ADD: declared new id(s) %s still hold the load-time generated hash in the output (element silently dropped)' % still[:5]
    if bad or bad_a or only_b: emit('ids: differ-outside %s undeclared-missing %s new %s' % (sorted(bad)[:5], sorted(bad_a)[:5], sorted(only_b)[:5]))
    if bad or bad_a or only_b: return 1, 'untouched elements: %d differ outside allowed, %d undeclared missing, %d new' % (len(bad), len(bad_a), len(only_b))
    return 0, 'control and output open clean, readback exact (%d expectations), only the allowed ids differ in Revit (%d elements)' % (npass, len(a))

DOC_EXT = ('.rvt', '.rte', '.rfa', '.rft')

def doc_ext(out, orig):
    """guest file extension for an edited output: an edit never changes the document kind, so use the ORIGINAL's extension (c3x-opusjudge 2026-11-22: 7 FAIL rows were
    Revit 'not a valid .rvt/.saved file, try .rte' on template outputs named .rvt/.saved by their maker, i.e. judge artifacts, not file verdicts)"""
    e = os.path.splitext(orig)[1].lower()
    return e if e in DOC_EXT else os.path.splitext(out)[1]

def open_flake(txt):
    """True for an open that Revit aborted with its generic 'Serious Error' dialog or OperationCanceled (observed non-deterministic on identical bytes), as opposed to a
    CorruptModel / CArchive / ModificationForbidden rejection of the file itself"""
    return 'RESULT fail' in txt and ('TaskDialog_Serious_Error_Occurred' in txt or 'OperationCanceledException' in txt) and not re.search(r'CorruptModel|CArchive|ModificationForbidden', txt)

def _cs_lit(s):
    """text -> body of a C# regular string literal: backslash, quote and every non-printable or non-ASCII char escaped (\\uXXXX, UTF-16 units),
    so a hostile expected value (quotes, CRLF, tab, BOM, CJK, non-BMP) reaches the twin edit intact instead of breaking the script compile (c5x-opusyears: 2021 hostile-string twin failed '; expected')"""
    o = []
    for ch in s:
        if ch == '\\': o.append('\\\\')
        elif ch == '"': o.append('\\"')
        elif 32 <= ord(ch) < 127 or ch == RS: o.append(ch)      # RS (chr 30) is legal raw in a C# literal and was always sent raw: keeps cached control script hashes
        else:
            b = ch.encode('utf-16-le')
            o.extend('\\u%04x' % int.from_bytes(b[i:i + 2], 'little') for i in range(0, len(b), 2))
    return ''.join(o)

def guest_cs_text():
    """guest C# template. The stored-warnings line (//WARNLINE, WARN/WARNCOUNT) is ON by default since 2026-11-22: it compiled and
    logged on Revit 2020/2021/2022/2023 (rme_basic 124 warnings each) and 2026 (HVAC 67). RVT_JUDGE1_WARN=0 strips it.
    It is logged only, never a verdict rule; the control cache key (sha of the .cs file) is unchanged."""
    return ''.join(l for l in open(CS).read().splitlines(True) if os.environ.get('RVT_JUDGE1_WARN') != '0' or '//WARNLINE' not in l)

def guest_run(guest, year, f, loc, par, tag, wd, tries=3, ed=(), twin='', timeout=0, ext=None):
    """one open of f in the guest; returns j1 text or None (infrastructure). ext: guest-side extension (default: f's own)"""
    base = tag + (ext or os.path.splitext(f)[1])
    cs = guest_cs_text()
    cs = cs.replace('__FILE__', 'C:/wl/' + base).replace('__TAG__', tag).replace('__SCREEN__', '1' if os.environ.get('RVT_JUDGE1_SCREEN') else '0').replace('__LOCIDS__', ','.join(loc)).replace('__TWIN__', _cs_lit(twin)).replace('__KEEP__', '1' if os.environ.get('RVT_JUDGE1_KEEP_SAVED') else '0').replace('__EDIDS__', ','.join(str(x) for x in ed)).replace('__PARITEMS__', _cs_lit(RS.join(par))).replace('__IDT__', 'long' if year >= 2024 else 'int')
    # Revit 2020-2023 API has no ElementId(long) constructor (CS1503 compile error): the id type is per year
    for k in range(tries):
        port = guest.fresh(year)
        if not port: time.sleep(60); continue
        guest.put(f, 'C:/wl/' + base, 900)
        # integrity of the transfer: a truncated/damaged guest copy opens as CorruptModelException (batch17 2026-11-16, same bytes had opened clean in batch15); compare the guest SHA-256 with the host's and re-send on mismatch, so a transfer fault is never reported as a corrupt output
        try:
            hs = hashlib.sha256(open(f, 'rb').read()).hexdigest().upper(); r = guest.gssh("(Get-FileHash -Algorithm SHA256 'C:/wl/%s').Hash" % base, 600)
            gs = ((getattr(r, 'stdout', r) or '').strip().split() or [''])[-1].upper()
            if len(gs) == 64 and gs != hs: print('guest copy of %s differs (host %s guest %s): re-sending' % (base, hs[:8], gs[:8])); continue
        except Exception: pass
        con = guest.run_job(year, port, cs, tag, (timeout or int(os.environ.get('RVT_JUDGE1_TIMEOUT', '1500'))))
        lf = os.path.join(wd, tag + '_j1.txt')
        if os.path.exists(lf): os.remove(lf)
        guest.get('C:/wl/out/%s_j1.txt' % tag, lf, 600)
        if os.environ.get('RVT_JUDGE1_KEEP_SAVED'):      # evidence helper: pull the Revit-made SaveAs copy of this file (to a dir of your choice) and remove it in the guest
            ext = os.path.splitext(f)[1]; kd = os.environ['RVT_JUDGE1_KEEP_SAVED']; os.makedirs(kd, exist_ok=True)
            try:      # c4x-opusyears: an evidence copy must never abort the verdict (j234: the lane3 copy of a twin's saved file hung 900 s and the TimeoutExpired killed the whole batch)
                if guest.get('C:/wl/out/%s_j1saved%s' % (tag, ext), os.path.join(kd, '%s_revit_saved%s' % (tag, ext)), 900): print('KEPT Revit-saved copy of %s -> %s' % (tag, kd), flush=True)
            except Exception as _kx: print('KEEP_SAVED copy of %s failed (%s): verdict continues without it' % (tag, type(_kx).__name__), flush=True)
            try: guest.gssh("Remove-Item -Force -EA 0 'C:/wl/out/%s_j1saved%s'" % (tag, ext), 60)
            except Exception: pass
        try: guest.gssh("Remove-Item -Force -EA 0 'C:/wl/%s','C:/wl/out/%s_j1.txt'" % (base, tag), 60)
        except Exception: pass
        txt = open(lf, errors='replace').read() if os.path.exists(lf) else ''
        if 'RESULT' in txt: return txt
        open(os.path.join(wd, tag + '_console%d.txt' % k), 'w').write(con or '')
        if 'RESULT fail' in (con or ''): return con      # the job ran and failed to open: that IS the observation (the file write may not have happened)
        guest.down(year)      # hang / crash / no output: fresh Revit for the retry
    return None

def twin_usable(tt):
    """a twin log counts only if the twin edit was applied AND Revit raised no Error-severity failure: an unresolved Error rolls the twin transaction back, so the
    twin then equals the control (c4x-opusyears j86: column rotate -> 'Can't project Analytical Model', twin hash of the rotated column == control) and must not be
    used as evidence for 'Revit-derived dependent' or 'transient first-open'. 47 twin logs on disk: only those 2 carried a FAILURE Error line."""
    return bool(tt) and 'TWIN applied' in tt and not any(l.startswith('FAILURE Error') for l in tt.splitlines())

def twin_refused(tt):
    """c3x-opusjudge 237 (Revit 2026 VM, Structural sample TextNoteType 388 Width Factor 0): Revit's own Parameter.Set of the SAME value returned false
    ('twin parameter set refused') or threw an argument exception, while our saved file opened clean and read the value back: a value Revit itself
    cannot store. Was reported 'no usable twin, PASS kept (infra)'. Returns a FAIL reason or ''. 'twin parameter unusable' (read-only in the API) stays infra."""
    for l in (tt or '').splitlines():
        if l.startswith('RESULT fail phase=twin') and ('twin parameter set refused' in l or 'ArgumentOutOfRangeException' in l or 'ArgumentException' in l):
            return 'Revit refuses the same edit (its own Parameter.Set of this value fails: %s): the saved file holds a value Revit cannot store' % l.split('Exception:', 1)[-1].strip()[:160]
    return ''

def twin_strict_verdict(tt, pt, ch, oh, allowed, vol):
    """c4x-opusyears 78 (j86/j87): a move/rotate PASS compares our output with the unedited control only, so elements Revit ALSO changes when it makes the same edit
    (framing attached to a moved column, analytical nodes, loads) were invisible: our file kept them unchanged, opened clean, PASS. Returns a FAIL reason or ''.
    (1) the Revit-made twin logged a FAILURE Error: Revit refuses this edit (rolls it back), so our file holds a state Revit will not create;
    (2) ids whose twin hash differs from the control while our output equals the control (not allowed, not control-volatile): Revit would change them, we did not."""
    if tt and 'TWIN applied' in tt and any(l.startswith('FAILURE Error') for l in tt.splitlines()):
        e = next(l for l in tt.splitlines() if l.startswith('FAILURE Error'))
        return 'Revit refuses the same edit: its twin failed (%s) and was rolled back' % e[len('FAILURE Error '):][:120]
    if pt is None: return ''
    miss = sorted(k for k in pt.keys() & ch.keys() & oh.keys() if pt[k] != ch[k] and oh[k] == ch[k] and k not in allowed and k not in vol)
    if miss: return 'Revit-made twin also changes %d element(s) that our output leaves unchanged: %s' % (len(miss), miss[:10])
    return ''

def twin_flap_ids(t2, ch, ids):
    """c3x-opusjudge 2026-11-28: ids whose hash in a SECOND Revit-made twin of the same edit equals the control: Revit's first twin changed them,
    the second did not, so the 'Revit also changes' miss is twin-side noise, not something Revit recomputes. VM: rst_basic 2020 door copy, joist
    AnalyticalModelStick 1315695 twin hashes e5010b8d / 0b5ccada / eda20078 / e5010b8d over 4 twins of one edit (control e5010b8d), params equal."""
    if not twin_usable(t2): return []      # an unapplied / rolled-back twin trivially equals the control
    e2 = parse(t2)['eh']
    return sorted(k for k in ids if k in e2 and k in ch and e2[k] == ch[k])

def twin_explain(t2, o2, ids):
    """'TWINEXPLAIN id: param: ours -> Revit' lines (output value first, twin value second) from two ED-dumped logs"""
    out = []
    if not t2 or not o2: return ['TWINEXPLAIN: no detail logs']
    dt, do = parse(t2)['ed'], parse(o2)['ed']
    for k in ids:
        a_, b_ = do.get(k, ''), dt.get(k, '')
        fa = dict(x.split('=', 1) for x in a_.split(';') if '=' in x); fb = dict(x.split('=', 1) for x in b_.split(';') if '=' in x)
        d = ['%s: %s -> %s' % (n, fa.get(n), fb.get(n)) for n in sorted(set(fa) | set(fb)) if fa.get(n) != fb.get(n)]
        out.append('TWINEXPLAIN %d %s: %s' % (k, b_.split('|')[0], ('; '.join(d) or 'params equal; tail ours %r twin %r' % (a_[-160:], b_[-160:]))[:700]))
    return out

def _tiny(a, b):
    try: x, y = float(a), float(b)
    except (TypeError, ValueError): return False
    return abs(x - y) <= 1e-9 * max(1.0, abs(x), abs(y))

def twin_tiny_only(t2, o2, ids):
    """c4x-opusyears j91: Revit recomputes a host wall's Area / Volume when an insert moves and lands on the same value up to the last digits
    (81.826171874998991 vs 81.826171874999). True only if, for every id, ours and the twin differ in at least one parameter and EVERY differing
    parameter is numeric within 1e-9 relative, and nothing outside the parameter list (location / bbox tail) differs."""
    if not t2 or not o2: return False
    dt, do = parse(t2)['ed'], parse(o2)['ed']
    for k in ids:
        a_, b_ = do.get(k), dt.get(k)
        if not a_ or not b_: return False
        pa, pb = a_.split(';'), b_.split(';')
        fa = dict(x.split('=', 1) for x in pa if '=' in x); fb = dict(x.split('=', 1) for x in pb if '=' in x)
        if [x for x in pa if '=' not in x] != [x for x in pb if '=' not in x]: return False      # location / bbox / class tail must be identical
        d = [n for n in set(fa) | set(fb) if fa.get(n) != fb.get(n)]
        if not d or not all(_tiny(fa.get(n), fb.get(n)) for n in d): return False
    return True

def bb_ids(exp, out_txt=''):
    """ids whose instance bbox must equal the Revit-made twin's: type changes (c3x-opusjudge 2026-11-28 VM proof: Structural 2024 588559 retyped with a stale
    derived symbol opened clean with the new type id but kept the OLD bbox, 3.33 ft wide vs 4.17 in Revit's own ChangeTypeId twin)"""
    return sorted({str(e['eid']) for e in exp if (e['kind'] == 'param' and e.get('type') == 'Changed') or e['kind'] in ('move', 'rotate', 'resize')} | set(re.findall(r'^TYPEINST \d+ (\d+)\s*$', out_txt or '', re.M)), key=int)      # c3x-opusjudge 215: + placed instances of an edited type (guest TYPEINST lines in our output)      # move/rotate too (item 176); the BB line is emitted for every model-category element (walls, floors, FIs; c3x-opusjudge 2026-11-28)

def parse_bb(txt):
    return {int(m[0]): [float(x) for x in m[1:]] for m in re.findall(r'^BB (\d+) (\S+) (\S+) (\S+) (\S+) (\S+) (\S+)\s*$', txt or '', re.M)}

def twin_bbox_verdict(tt, out_txt, ids, tol=1e-3):
    """'' or a FAIL reason: an id in ids whose bbox in our output differs from the Revit-made twin's (both must carry a BB line; a missing line
    on either side is no verdict, the twin may be unusable)"""
    bt, bo = parse_bb(tt), parse_bb(out_txt); bad = []
    for k in [int(x) for x in ids]:
        if k in bt and k in bo and any(abs(a - b) > tol for a, b in zip(bt[k], bo[k])): bad.append((k, bo[k], bt[k]))
    if not bad: return ''
    k, o, t = bad[0]
    return 'geometry differs from the Revit-made twin on %d element(s) %s: ours bbox %s, Revit %s (open-clean but wrong geometry)' % (len(bad), [b[0] for b in bad], o, t)

def twin_add_bbox_verdict(tt, out_txt, exp, tol=1e-3):
    """c3x-opusjudge 2026-11-28 (item 197): '' or a FAIL reason for ADD 'at' cases with a 'like' template: Revit's own twin copies the template onto 'pos'
    (TWINCOPY like -> new) and reads the copy back; our new element's bbox must equal that copy's bbox. Without it an ADD clone whose cached geometry
    stayed at the template position PASSed on location alone. No verdict when the copy made more than one element or a BB line is missing."""
    cp = {int(m[0]): [int(x) for x in m[1].split(',') if x] for m in re.findall(r'^TWINCOPY (\d+) -> ([\d,]*)\s*$', tt or '', re.M)}
    pl = {int(m[0]): [int(m[1])] for m in re.findall(r'^TWINPLACE (\d+) -> (\d+)\s*$', tt or '', re.M)}
    bt, bo = parse_bb(tt), parse_bb(out_txt); bad = []
    for e in exp:
        if e.get('kind') != 'at': continue
        if isinstance(e.get('place'), dict) and len(pl.get(e['place'].get('symbol'), [])) == 1: k, y = int(e['eid']), pl[e['place']['symbol']][0]
        elif isinstance(e.get('like'), int) and len(cp.get(e['like'], [])) == 1: k, y = int(e['eid']), cp[e['like']][0]
        else: continue
        if k in bo and y in bt and any(abs(a - b) > tol for a, b in zip(bo[k], bt[y])): bad.append((k, y, bo[k], bt[y]))
    if not bad: return ''
    k, y, o, t = bad[0]
    return 'ADD geometry differs from the Revit-made copy on %d element(s): ours %d bbox %s, Revit copy %d bbox %s (open-clean but wrong geometry)' % (len(bad), k, o, y, t)

def stale_case(exp):
    """True when the expectations declare an edit (anything but an identity / no-op case): such a case cannot have an output equal to the original"""
    return any(e.get('kind') in ('move', 'rotate', 'resize', 'absent', 'at', 'present', 'param', 'delete') for e in exp)

def fill_twin_type(exp, par):
    """c3x-opusjudge 2026-11-28 (item 199): a 'Changed' expectation on the Type parameter without twin_type had no Revit-made twin (title block
    2024, item 196), so its PASS was not strict. The new type id is what our output reads back (ElementId storage), so Revit's own ChangeTypeId to
    that id is the twin. Returns a new list; other expectations unchanged."""
    out = []
    for e in exp:
        if e.get('kind') == 'param' and e.get('type') == 'Changed' and e.get('name') in ('Type', 'Family and Type') and not isinstance(e.get('twin_type'), int):
            v = par.get((int(e['eid']), e['name']))      # 'Family and Type' (title block 2024 rt_ours, item 196) is the same type reference
            m = re.fullmatch(r'(?:eid:)?(\d+)', str(v[1]).strip()) if v and v[0] == 'ElementId' else None      # readback form 'value=eid:589760'
            if m: e = dict(e, twin_type=int(m.group(1)))
        out.append(e)
    return out

def twin_string(exp):
    """expectations -> twin edit list for tools/rvt_judge1.cs, or '' if any kind is unsupported (then no twin is attempted)"""
    out = []
    for e in exp:
        if e['kind'] == 'move': out.append('move|%d|%r|%r|%r' % (e['eid'], *[float(x) for x in e['d']]))
        elif e['kind'] == 'rotate': out.append('rotate|%d|%r' % (e['eid'], float(e['deg'])))
        elif e['kind'] == 'resize': out.append('resize|%d|%r' % (e['eid'], float(e['dlen'])))      # c1x-rvtmove 2026-11-30: wall end extension twin
        elif e["kind"] in ("delete", "absent"): out.append('delete|%d' % e['eid'])
        elif e['kind'] == 'at' and isinstance(e.get('place'), dict) and e.get('pos') and len(e['pos']) == 3: out.append('place|%d|%d|%r|%r|%r|%s' % (e['place']['symbol'], e['place']['level'], *[float(x) for x in e['pos']], e['place'].get('stype', 'Column')))      # c3x-opusjudge 2026-11-28: generated ADD twin (NewFamilyInstance)
        elif e['kind'] == 'at' and isinstance(e.get('like'), int) and e.get('pos') and len(e['pos']) == 3: out.append('copyto|%d|%r|%r|%r' % (e['like'], *[float(x) for x in e['pos']]))      # c3x-opusjudge 2026-11-28: ADD twin, Revit copies template e['like'] onto e['pos']
        elif e['kind'] == 'param' and e.get('type') == 'Double' and isinstance(e.get('twin_famparam'), str) and '|' not in e['twin_famparam']: out.append('famparam|%d|%s|%r' % (e['eid'], e['twin_famparam'], float(e['twin_value'] if 'twin_value' in e else e['value'])))      # c6x-opusfams 68: label-driven family edit, Revit twin through FamilyManager.Set (a locked Extrusion End cannot be set directly: 'Constraints are not satisfied')
        elif e['kind'] == 'param' and e.get('type') in ('Integer', 'Int', 'Double', 'String') and '|' not in str(e['value']) and RS not in str(e['value']): out.append('param|%d|%s|%s' % (e['eid'], e['name'], e['value']))
        elif e['kind'] == 'param' and e.get('type') == 'ElementId' and isinstance(e.get('value'), int): out.append('param|%d|%s|%d' % (e['eid'], e['name'], e['value']))      # c4x-opusyears 120
        elif e['kind'] == 'param' and e.get('type') == 'Changed' and isinstance(e.get('twin_type'), int): out.append('chtype|%d|%d' % (e['eid'], e['twin_type']))      # c4x-opusyears 118: change_type twin
        else: return ''
    return RS.join(out)

def watchdog_limit(n_cases, n_years):
    """seconds a batch may hold the lane: generous (b10: 2 cases, 2 years held 773 s, limit 2700 s) but bounded. RVT_JUDGE1_MAX_SEC overrides."""
    return int(os.environ.get('RVT_JUDGE1_MAX_SEC') or 900 + 500 * n_cases + 400 * n_years)

def _arm_watchdog(n_cases, n_years, rd):
    """infrastructure hang (Revit never ready on a wedged lane: b9/b11 polled the guest for 35 min) -> INFRA exit 3, lane out of rotation, lock freed by process exit. Checks are not touched."""
    import threading
    lim = watchdog_limit(n_cases, n_years)
    def fire():
        print('INFRA watchdog: lane held more than %d s without finishing, exiting 3 (lane marked degraded)' % lim, flush=True)
        try: open(os.path.join(rd, 'degraded'), 'w').write(str(time.time()))
        except Exception: pass
        os._exit(3)
    t = threading.Timer(lim, fire); t.daemon = True; t.start()
    return t

CTL_INDEX = 'ctlindex.jsonl'

def index_control(cac, year, osha, cshash, loc, par, cf):
    """record which ids a cached control file holds readback for, so a later batch whose ids are a SUBSET reuses it"""
    import json as _j
    with open(os.path.join(cac, CTL_INDEX), 'a') as fh: fh.write(_j.dumps({'year': str(year), 'osha': osha, 'cs': cshash, 'loc': sorted(map(str, loc)), 'par': sorted(par), 'file': os.path.basename(cf)}) + '\n')

def cached_control_superset(cac, year, osha, cshash, loc, par):
    """c1x-opusjudge 2026-11-22: the control key includes the exact id set, so 63 percent of controls (176 runs, 9.05 h of 25.8 h lane hold)
    were re-run for an unedited original already dumped with other ids. The element-hash dump is the same for any id set and the readback
    (X.evaluate) looks up only the case's own ids, so a clean cached control of the same (year, sample sha, guest script) whose ids COVER the
    requested ones is an equal control. Returns its path or None."""
    import json as _j
    p = os.path.join(cac, CTL_INDEX)
    if not os.path.exists(p): return None
    want_l, want_p = set(map(str, loc)), set(par)
    for l in open(p):
        try: r = _j.loads(l)
        except ValueError: continue
        if r.get('year') == str(year) and r.get('osha') == osha and r.get('cs') == cshash and want_l <= set(r['loc']) and want_p <= set(r['par']):
            f = os.path.join(cac, r['file'])
            if os.path.exists(f): return f
    return None

def judge_batch(cases, wd):
    """cases: [dict(year, orig, out, exp, allowed, name)] -> list of (case, code, why). One lane lock for everything."""
    import guest
    os.makedirs(wd, exist_ok=True); os.makedirs(CAC := CACHE, exist_ok=True); cshash = sha(CS)[:12]
    os.environ.setdefault('RVT_WARM', '1')
    ctl = {}      # (year, orig sha) -> (loc ids, par items) union over the batch
    for c in cases:
        c['osha'] = sha(c['orig']); loc, par = ids_for(c['exp'], c['allowed']); k = (c['year'], c['osha'])
        u = ctl.setdefault(k, (set(), set())); u[0].update(loc); u[1].update(par)
    res = []; t_enq = time.time()
    with guest.vmlock() as lk:
        t_acq = time.time(); print('LOCK lane=%s wait=%.0fs' % (os.path.basename(guest.RD.rstrip('/')), t_acq - t_enq), flush=True)
        _arm_watchdog(len(cases), len({c['year'] for c in cases}), guest.RD)
        if os.environ.get('RVT_JUDGE1_SCREEN'):      # SCREEN mode (batch judge): audit-open + close only, no control, no dump, no SaveAs/reopen. Verdict = opens / does not open (CorruptModel text kept). One row per file, written at once.
            import json as _j
            for c in cases:
                t0 = time.time(); osha = sha(c['out']); txt = guest_run(guest, c['year'], c['out'], [], [], 'j1s%s' % osha[:8], wd)
                if not txt: code, why = 3, 'INFRA no Revit output'
                elif 'RESULT ok screen' in txt: code, why = 0, 'SCREEN opens (audit open + close; no readback)'
                else:
                    m = re.search(r'RESULT fail (.*)', txt); code, why = 1, 'SCREEN rejected: %s' % ((m.group(1) if m else 'no RESULT')[:220])
                    if 'Try changing the file' in why: code = 3; why = 'INFRA wrong file extension for the document kind, not a file verdict: ' + why
                    for k in ('EXFULL', 'DETACH_RETRY'):
                        mm = re.search(r'^%s (.*)$' % k, txt, re.M)
                        if mm: why += ' | %s %s' % (k, mm.group(1)[:80])
                pr = parse(txt or ''); why += ' [open %s ms, total %s ms, sec %.0f, sha %s]' % (pr['t_open'], pr['t_total'], time.time() - t0, osha[:12])
                print('CASE', c['name'], ['PASS', 'FAIL', 'NOORACLE', 'INFRA'][code], why, flush=True); res.append((c, code, why))
                open(os.path.expanduser(os.environ.get('RVT_JUDGE1_SCREEN_LEDGER', '~/demo-state/rvt-edit/judge1-screen.jsonl')), 'a').write(_j.dumps({'ts': time.strftime('%Y-%m-%d %H:%M:%S'), 'year': c['year'], 'name': c['name'], 'out_sha': osha[:16], 'verdict': ['PASS', 'FAIL', 'NOORACLE', 'INFRA'][code], 'why': why[:300], 'sec': round(time.time() - t0, 1), 'lane': os.path.basename(guest.RD.rstrip('/'))}) + '\n')
            print('LOCK held=%.0fs cases=%d (screen)' % (time.time() - t_acq, len(cases)), flush=True)
            return res
        ctltxt = {}
        for (year, osha), (loc, par) in sorted(ctl.items()):
            loc = sorted(loc, key=int); par = sorted(par)
            key = hashlib.sha256(('%s|%s|%s|%s|%s' % (year, osha, cshash, ','.join(loc), RS.join(par))).encode()).hexdigest()[:24]
            cf = os.path.join(CAC, key + '.txt')
            if not os.path.exists(cf):
                sup = cached_control_superset(CAC, year, osha, cshash, loc, par)
                if sup: cf = sup; print('CONTROL superset', year, osha[:8], os.path.basename(sup), flush=True)
            if os.path.exists(cf): ctltxt[(year, osha)] = open(cf).read(); print('CONTROL cached', year, osha[:8], flush=True); continue
            orig = next(c['orig'] for c in cases if (c['year'], c['osha']) == (year, osha))
            t0 = time.time(); txt = guest_run(guest, year, orig, loc, par, 'j1c%s' % osha[:8], wd)
            print('CONTROL', year, osha[:8], 'sec=%.0f' % (time.time() - t0), 'ok' if txt and 'RESULT ok' in txt else 'NO-OUTPUT', flush=True)
            vf = os.path.join(CAC, 'volatile_%s_%s_%s.txt' % (year, osha[:24], cshash))      # noise floor is per sample, not per id set: reuse it
            if txt and parse(txt)['opened'] and os.path.exists(vf):
                txt += open(vf).read(); print('NOISE', year, osha[:8], 'cached', flush=True)
            elif txt and parse(txt)['opened'] and os.environ.get('RVT_JUDGE1_NOISE', '1') == '1':      # noise floor: a second open of the same control
                t2 = guest_run(guest, year, orig, loc, par, 'j1n%s' % osha[:8], wd)
                if t2 and parse(t2)['opened']:
                    a, b = parse(txt)['eh'], parse(t2)['eh']; vol = sorted(k for k in a.keys() & b.keys() if a[k] != b[k])
                    txt += ''.join('VOLATILE %d\n' % k for k in vol); print('NOISE', year, osha[:8], 'volatile ids', len(vol), flush=True)
                    open(vf, 'w').write(''.join('VOLATILE %d\n' % k for k in vol))
            ctltxt[(year, osha)] = txt
            if txt and parse(txt)['opened']: open(cf, 'w').write(txt); index_control(CAC, year, osha, cshash, loc, par, cf)      # only a clean control is cached
        for c in cases:
            loc, par = ids_for(c['exp'], c['allowed']); ctl_t = ctltxt.get((c['year'], c['osha']))
            if not ctl_t: res.append((c, 3, 'INFRA control produced no output')); continue
            t0 = time.time(); osha = sha(c['out'])
            if osha == c['osha'] and stale_case(c['exp']):      # c3x-opusjudge 218: a mutable in-place output restored to the original (s207 p5_inplace_mix_2024) is not a verdict on the writer
                why = 'NOORACLE case stale: the output file is byte-identical to the original but the case declares %d edit expectation(s) (file restored/overwritten after the case was made)' % len(c['exp'])
                print('CASE', c['name'], 'NOORACLE', why, flush=True); res.append((c, 2, why)); continue
            txt = guest_run(guest, c['year'], c['out'], loc, par, 'j1o%s' % osha[:8], wd, ext=doc_ext(c['out'], c['orig']))
            if not txt:      # c3x-opusjudge 2026-11-22: was silent (no CASE line, no ledger row): 7 of 22 b9 cases vanished this way. Still INFRA (never a verdict), but reported: the control opened, so a file that crashes/hangs Revit on every fresh try shows up here
                why = 'INFRA no Revit output for the output file (control opened clean; fresh retries gave no result: suspected Revit crash/hang on this file OR a lane fault; re-run before reading it as a file verdict) [sha %s]' % osha[:12]
                print('CASE', c['name'], 'INFRA', why, flush=True); res.append((c, 3, why))
                try:
                    import json as _j
                    open(os.path.expanduser(os.environ.get('RVT_JUDGE1_LEDGER', '~/demo-state/rvt-edit/judge1-verdicts.jsonl')), 'a').write(_j.dumps({'ts': time.strftime('%Y-%m-%d %H:%M:%S'), 'year': c['year'], 'name': c['name'],
                        'orig_sha': c['osha'][:16], 'out_sha': osha[:16], 'verdict': 'INFRA', 'why': why[:300], 'cs': cshash, 'lane': os.path.basename(guest.RD.rstrip('/')), 'agent': os.environ.get('RVT_AGENT', '')}) + '\n')
                except Exception as e: print('ledger write failed', e)
                continue
            flaky = ''
            if open_flake(txt):      # c3x-opusjudge 2026-11-22: identical 2026 bytes gave 'Serious Error' + OperationCanceled and 45 s later a clean full-readback PASS; re-open ONCE in a fresh (cold) Revit before any verdict
                w0 = os.environ.get('RVT_WARM'); os.environ['RVT_WARM'] = '0'
                try: t2 = guest_run(guest, c['year'], c['out'], loc, par, 'j1r%s' % osha[:8], wd, ext=doc_ext(c['out'], c['orig']))
                finally:
                    if w0 is None: os.environ.pop('RVT_WARM', None)
                    else: os.environ['RVT_WARM'] = w0
                flaky = ' [first open: Serious Error/OperationCanceled; re-opened in a fresh Revit: %s]' % ('same' if not t2 or open_flake(t2) else 'opened')
                if t2: txt = t2
            lines = []; code, why = verdict(parse(ctl_t), parse(txt), c['exp'], c['allowed'], lines.append); why += flaky
            if code == 1 and 'Try changing the file' in why: code, why = 3, 'INFRA wrong file extension for the document kind, not a file verdict: ' + why      # .rte content under a .rvt/.saved name (2026-11-22)
            eo = None
            if code == 1 and why.startswith('untouched') and os.environ.get('RVT_JUDGE1_EXPLAIN', '1') == '1':
                pc, po = parse(ctl_t), parse(txt); ids = sorted((k for k in pc['eh'].keys() & po['eh'].keys() if pc['eh'][k] != po['eh'][k] and k not in c['allowed'] and k not in pc['volatile']))[:20]
                ec = guest_run(guest, c['year'], c['orig'], [], [], 'j1x%s' % c['osha'][:8], wd, ed=ids); eo = guest_run(guest, c['year'], c['out'], [], [], 'j1y%s' % osha[:8], wd, ed=ids, ext=doc_ext(c['out'], c['orig']))
                newvol = []
                if ec and eo:
                    dc, do = parse(ec)['ed'], parse(eo)['ed']
                    for k in ids:
                        a_, b_ = dc.get(k, ''), do.get(k, '')
                        if pc['eh'][k] == parse(ec)['eh'].get(k) and po['eh'][k] == parse(eo)['eh'].get(k):
                            fa = dict(x.split('=', 1) for x in a_.split(';') if '=' in x); fb = dict(x.split('=', 1) for x in b_.split(';') if '=' in x)
                            lines.append('EXPLAIN %d %s: %s' % (k, a_.split('|')[0], '; '.join('%s: %s -> %s' % (n, fa.get(n), fb.get(n)) for n in sorted(set(fa) | set(fb)) if fa.get(n) != fb.get(n))[:600] or 'params equal; tail %r -> %r' % (a_[-160:], b_[-160:])))
                        elif pc['eh'][k] != parse(ec)['eh'].get(k): lines.append('EXPLAIN %d unstable in the UNEDITED control: hash changed between two opens (volatile)' % k); newvol.append(k)
                        else: lines.append('EXPLAIN %d unstable only in the output: hash changed between two opens of the output (kept as FAIL)' % k)
                    if newvol and set(newvol) >= set(ids) and volatile_flip_ok(why):      # every differing id is proven volatile on the unedited control AND nothing else failed (no missing, no new element)
                        vf = os.path.join(CAC, 'volatile_%s_%s_%s.txt' % (c['year'], c['osha'][:24], cshash)); open(vf, 'a').write(''.join('VOLATILE %d\n' % k for k in newvol))
                        code, why = 0, 'control and output open clean, readback exact, differing ids %s proven volatile on the unedited control (added to the noise floor)' % newvol
            want_strict = os.environ.get('RVT_JUDGE1_TWIN_STRICT', '1') == '1' and (os.environ.get('RVT_JUDGE1_STRICT_ALL', '1') == '1' or any(e.get('kind') in ('move', 'rotate') or e.get('strict') or (e.get('kind') == 'param' and e.get('type') == 'Changed') for e in c['exp']))      # c3x-opusjudge 2026-11-28: also applied when an 'untouched' FAIL was turned into PASS by the twin below (that path skipped the strict rules: non-derived change_type 671837 PASSed with the old bbox)
            strict = os.environ.get('RVT_JUDGE1_TWIN_STRICT', '1') == '1' and code == 0 and (os.environ.get('RVT_JUDGE1_STRICT_ALL', '1') == '1' or any(e.get('kind') in ('move', 'rotate') or e.get('strict') or (e.get('kind') == 'param' and e.get('type') == 'Changed') for e in c['exp']))      # c4x-opusyears 78 (+120: an expectation with strict=true, e.g. a type parameter edit whose instances Revit may regenerate): move/rotate PASS needs the Revit twin
            force_twin = (os.environ.get('RVT_JUDGE1_TWIN_FORCE') == '1' or strict) and code == 0      # FORCE alone is evidence only; STRICT can turn a PASS into a FAIL (see twin_strict_verdict)
            tt = None
            if (force_twin or (code == 1 and why.startswith('untouched') and ', 0 undeclared missing, 0 new' in why)) and os.environ.get('RVT_JUDGE1_TWIN', '1') == '1':
                # c8x-rvtjudge: every id still differing outside the allowed list must be PROVEN, never declared away:
                #  (a) DEPENDENT: its hash in our output equals its hash in the Revit-made twin (same API edit applied inside Revit to the unedited file), or
                #  (b) TRANSIENT first-open: our output's two opens disagree on it, its settled (second-open) hash equals the control's (and the twin's), and its element class is one that
                #      also flaps in the unedited control of this sample (the control noise floor). Anything else keeps the FAIL.
                pc, po = parse(ctl_t), parse(txt); pe = parse(eo) if eo else None; pt = None
                tw = twin_string(fill_twin_type(c['exp'], po['par']))      # c3x-opusjudge 199: a 'Changed' Type case without twin_type gets it from our output readback
                if tw:
                    tt = guest_run(guest, c['year'], c['orig'], bb_ids(c['exp'], txt), [], 'j1t%s' % osha[:8], wd, tries=2, twin=tw, timeout=420)
                    if twin_usable(tt) and parse(tt)['opened']: pt = parse(tt)['eh']
                    else: lines.append('TWIN: no usable twin (%s)' % ((tt or '')[:150].replace(chr(10), ' ') if tt else 'no output'))
                if pt is not None:      # c6x-opusfams item 98 (evidence only, verdict unchanged): ALLOWED ids are excluded from every twin check, so the edited element itself
                    # was never compared with Revit's own edit (a vendor-original link delete kept a stale link-type bbox, item 88). List where our output differs from the twin.
                    ad = sorted(k for k in c['allowed'] if k in pt and k in po['eh'] and pt[k] != po['eh'][k] and k not in pc['volatile'])
                    lines.append('TWIN-ALLOWED: %d allowed id(s) differ output vs Revit-made twin: %s' % (len(ad), ad[:10]))
                if force_twin: lines.append('TWINFORCE: twin %s; ids differing output vs twin (outside allowed, not volatile): %s' % ('usable' if pt is not None else 'NOT usable', sorted(k for k in (pt or {}).keys() & po['eh'].keys() if pt[k] != po['eh'][k] and k not in c['allowed'] and k not in pc['volatile'])[:10] if pt is not None else 'n/a'))
                vol = pc['volatile']; volcls = {pc['ec'].get(k) for k in vol} - {None}
                rest = sorted(k for k in pc['eh'].keys() & po['eh'].keys() if pc['eh'][k] != po['eh'][k] and k not in c['allowed'] and k not in vol)
                dep, tra, bad = classify_extra(rest, pc, po, pe, pt, volcls)
                lines.append('TWIN: %d differing ids: %d Revit-derived dependents %s, %d transient first-open %s, %d unexplained %s; control noise classes %s' % (len(rest), len(dep), dep[:8], len(tra), tra[:8], len(bad), bad[:8], sorted(volcls)))
                if rest and not bad: code, why = 0, 'control and output open clean, readback exact; extra differing ids all proven: %d Revit-derived dependents (equal the Revit-made twin), %d transient first-open (settled hash equals control and twin, class flaps in the unedited control)' % (len(dep), len(tra))
                if (strict or want_strict) and code == 0 and tw and twin_refused(tt) and os.environ.get('RVT_JUDGE1_TWIN_REFUSED', '1') == '1': code, why = 1, twin_refused(tt)
                if (strict or want_strict) and code == 0:
                    sv = twin_strict_verdict(tt, pt, pc['eh'], po['eh'], c['allowed'], vol)
                    if not sv and pt is not None: sv = twin_bbox_verdict(tt, txt, bb_ids(c['exp'], txt))      # c3x-opusjudge 2026-11-28
                    if not sv and pt is not None: sv = twin_add_bbox_verdict(tt, txt, c['exp'])      # c3x-opusjudge item 197
                    if sv: code, why = 1, sv
                    if sv.startswith('Revit-made twin also changes') and os.environ.get('RVT_JUDGE1_TWIN_EXPLAIN', '1') == '1':      # c4x-opusyears 94: one more twin + output open with ED detail for the missed ids, so the FAIL says WHAT Revit changes
                        try:
                            mi = [int(x) for x in re.findall(r'\d+', sv.split(':', 1)[1])][:6]
                            t2 = guest_run(guest, c['year'], c['orig'], [], [], 'j1u%s' % osha[:8], wd, tries=1, twin=tw, timeout=420, ed=mi)
                            o2 = guest_run(guest, c['year'], c['out'], [], [], 'j1v%s' % osha[:8], wd, tries=1, ed=mi, ext=doc_ext(c['out'], c['orig']))
                            lines.extend(twin_explain(t2, o2, mi))
                            _fl = twin_flap_ids(t2, pc['eh'], mi)      # c3x-opusjudge 2026-11-28
                            if len(mi) == len([int(x) for x in re.findall(r'\d+', sv.split(':', 1)[1])]) and _fl == sorted(mi) and os.environ.get('RVT_JUDGE1_TWIN_FLAP', '1') == '1':
                                code, why = 0, 'control and output open clean, readback exact; the Revit-made twin change on %s did not reproduce (second twin of the same edit equals the control: twin-side hash noise)' % mi
                                lines.append('TWINFLAP %s' % mi)
                                _gv = twin_bbox_verdict(tt, txt, bb_ids(c['exp'], txt)) or twin_add_bbox_verdict(tt, txt, c['exp'])      # the flap override must not skip the geometry checks
                                if _gv: code, why = 1, _gv
                            if len(mi) == len([int(x) for x in re.findall(r'\d+', sv.split(':', 1)[1])]) and twin_tiny_only(t2, o2, mi):      # every missed id explained and every difference is float recomputation noise
                                code, why = 0, 'control and output open clean, readback exact; Revit-made twin differs only by float recomputation noise (<= 1e-9 relative) on %s' % mi
                        except Exception as x: lines.append('TWINEXPLAIN failed: %s' % x)
                    elif pt is None: lines.append('TWINSTRICT: no usable twin output, PASS kept (infra)')
            pr = parse(txt); why += ' [open %s ms, total %s ms, sec %.0f, sha %s]' % (pr['t_open'], pr['t_total'], time.time() - t0, osha[:12])
            open(os.path.join(wd, c['name'] + '.verdict.txt'), 'w').write('\n'.join(lines + [str(code) + ' ' + why]) + '\n')
            print('CASE', c['name'], ['PASS', 'FAIL', 'NOORACLE', 'INFRA'][code], why, flush=True); res.append((c, code, why))
            try:      # verdict ledger: calibration data for offline prechecks and skip-if-already-judged (same output sha + same guest script)
                import json as _j
                open(os.path.expanduser(os.environ.get('RVT_JUDGE1_LEDGER', '~/demo-state/rvt-edit/judge1-verdicts.jsonl')), 'a').write(_j.dumps({'ts': time.strftime('%Y-%m-%d %H:%M:%S'), 'year': c['year'], 'name': c['name'],
                    'orig_sha': c['osha'][:16], 'out_sha': osha[:16], 'verdict': ['PASS', 'FAIL', 'NOORACLE', 'INFRA'][code], 'why': why[:300], 'cs': cshash, 'lane': os.path.basename(guest.RD.rstrip('/')),
                    'agent': os.environ.get('RVT_AGENT', '')}) + '\n')
            except Exception as e: print('ledger write failed', e)
        if os.environ.get('RVT_WARM') == '1':
            for y in sorted({c['year'] for c in cases}): guest.down(y)      # leave the lane clean
        print('LOCK held=%.0fs cases=%d' % (time.time() - t_acq, len(cases)), flush=True)
    return res

def classify_extra(rest, pc, po, pe, pt, volcls):
    """split ids that differ outside the allowed list into (dependent, transient, unexplained); transient REQUIRES a usable Revit-made twin (pt)"""
    dep, tra, bad = [], [], []
    for k in rest:
        if pt is not None and pt.get(k) == po['eh'][k]: dep.append(k)
        elif pe and pt is not None and pe['eh'].get(k) != po['eh'][k] and pe['eh'].get(k) == pc['eh'][k] and pt.get(k) == pe['eh'][k] and po['ec'].get(k) in volcls: tra.append(k)
        else: bad.append(k)
    return dep, tra, bad

def load_case(year, orig, out, expf, allowed, name=None):
    return {'year': int(year), 'orig': os.path.abspath(orig), 'out': os.path.abspath(out), 'exp': json.load(open(expf)) if expf not in ('', '-') else [],
            'allowed': {int(x) for x in allowed.split(',') if x.strip()}, 'name': name or os.path.basename(out).rsplit('.', 1)[0]}

if __name__ == '__main__':
    a = sys.argv[1:]
    if a and a[0] == '--batch':
        wd = a[2] if len(a) > 2 else os.path.expanduser('~/c4x-judge1/batch_%d' % time.time())
        cases = [load_case(*l.rstrip('\n').split('\t')) for l in open(a[1]) if l.strip() and not l.startswith('#')]
        r = judge_batch(cases, wd)
        print('BATCH', {k: sum(1 for x in r if x[1] == i) for i, k in enumerate(['PASS', 'FAIL', 'NOORACLE', 'INFRA'])})
        sys.exit(0 if all(x[1] == 0 for x in r) else 1)
    if len(a) < 5: sys.exit(__doc__)
    wd = a[5] if len(a) > 5 else os.path.expanduser('~/c4x-judge1/single')
    (c, code, why), = judge_batch([load_case(*a[:5])], wd)
    print(open(os.path.join(wd, c['name'] + '.verdict.txt')).read().rstrip().rsplit('\n', 1)[0] if code < 3 and os.path.exists(os.path.join(wd, c['name'] + '.verdict.txt')) else '')
    print('JUDGE PASS (%s)' % why if code == 0 else 'JUDGE FAIL %s' % why if code == 1 else 'JUDGE NOORACLE %s' % why if code == 2 else 'JUDGE INFRA %s' % why)
    sys.exit(code)
