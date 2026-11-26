#!/usr/bin/env python3
"""rvt2text - plain-text extraction from Revit files (.rvt .rfa .rte .rft) with no Autodesk/vendor SDK code.

Output (UTF-8 text on stdout) is meant for full-text indexers (recoll filter, chroma loader):
  header + project metadata, editors, external references, sheets (number / name / dates), and the distinct
  human-readable strings found in the model data (family, type, material, level, room, text-note names, ...).

Bounded memory: partitions are decoded one gzip segment at a time. Every stage is wrapped so one failing stage never
loses the others; the exit status is 0 whenever any text was produced.

Usage:  rvt2text.py FILE [--max-strings N] [--json]
        rvt2text.py --jsonl FILE [FILE ...] [--timeout=SEC] [--max-mem=MB]   one JSON line per file (schema_version 1: file,status,errors,exit,size,seconds,text); exit = worst code
"""
import sys, os, re, io, zlib, struct, zipfile, collections, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olefile
from rvtfmt import strip_pages, inflate_stream, GZ, bounded_inflate
import fmt_parser as fp
import export_schemas as ES
import rvt_elements as RE

NOISE = re.compile(r'^(autodesk\.|revit\.local|SecretInternal|common_|unifiedbitmap|urn:|[0-9a-f]{8}-[0-9a-f]{4}-|.*_colorspace$|.*\.fbx$)', re.I)
SKIP_EXACT = {'Arial', 'Type', 'Name', 'Generic', '<None>', 'auto', 'all', 'Solid', 'Hidden'}
PR = re.compile(rb'(?:[\x20-\x7e]\x00){3,}')

def segments(stored):
    """Yield decoded chunks of one (possibly multi-member) paged stream, one gzip member at a time."""
    data = strip_pages(stored); mv = memoryview(data); pos = 0
    while True:
        i = data.find(GZ, pos)
        if i < 0: return
        d = zlib.decompressobj(-15)
        try: out = bounded_inflate(d, mv[i + 10:])
        except zlib.error: pos = i + 4; continue
        yield out
        pos = len(data) - len(d.unused_data)

def damaged_members(stored):
    """number of gzip members that carry a valid 24-byte segment header but fail inflate or the gzip CRC32/ISIZE trailer.
    Bare marker bytes inside bulk data (no valid header in front) are not counted: 0 on all 78 clean corpus files (2017-2026)."""
    data = strip_pages(stored); mv = memoryview(data); pos = 0; bad = 0
    while True:
        i = data.find(GZ, pos)
        if i < 0: return bad
        d = zlib.decompressobj(-15)
        try:
            out = bounded_inflate(d, mv[i + 10:]); tail = d.unused_data
            if len(tail) >= 8 and struct.unpack('<II', tail[:8]) == (zlib.crc32(out) & 0xffffffff, len(out) & 0xffffffff):
                pos = len(data) - len(tail) + 8; continue
        except zlib.error: pass
        if i >= 24 and 18 <= struct.unpack_from('<I', data, i - 16)[0] < len(data) - i + 8: bad += 1
        pos = i + 4

def single_member_intact(stored):
    """True when the stream is ONE gzip member (prefix 0..16 bytes) whose CRC32/ISIZE trailer matches. A directory entry whose size was reduced below the real chain cuts the tail off silently (ElemTable -1 byte read 777 of 892 records, -4096 read 430). True for all 98 Global/* + Formats/Latest streams of 14 corpus/sample files."""
    data = strip_pages(stored); i = data.find(GZ)
    if i < 0 or i > 16: return True            # not this layout: nothing to judge
    d = zlib.decompressobj(-15)
    try: out = bounded_inflate(d, data[i + 10:])
    except zlib.error: return False
    t = d.unused_data
    return len(t) >= 8 and struct.unpack('<II', t[:8]) == (zlib.crc32(out) & 0xffffffff, len(out) & 0xffffffff)

def partition_cut(stored):
    """True when a partition stream ends inside a gzip member: walk the members by the compressed size in their 24-byte segment header and see one run past the end of the stream (directory size cut: Partitions/868 of the 2014 Levels sample cut by 1.7 MB decoded 15.9 of 25.4 MB with no error). Only judged when the first members chain regularly (gap <= 64 bytes, as in every 2014+ file); the 2011 layout does not and is left alone. 0 cuts in 202 clean partitions of the corpus."""
    data = strip_pages(stored); pos = 0; prev = None; n = 0
    while True:
        i = data.find(GZ, pos)
        if i < 0: return False
        if i >= 24:
            sz = struct.unpack_from('<I', data, i - 16)[0]
            if 18 <= sz < (1 << 30):
                if n < 3 and prev is not None and not 0 <= i - prev <= 64: return False
                n += 1; prev = i + sz - 8
                if prev > len(data): return True
                pos = max(prev, i + 4); continue
        pos = i + 4

def _member_spans(data):
    """(start, end) of each gzip member using the compressed size in the 24-byte segment header in front of it (no inflating needed)"""
    spans = []; pos = 0
    while True:
        i = data.find(GZ, pos)
        if i < 0: return spans
        if i >= 24:
            size = struct.unpack_from('<I', data, i - 16)[0]
            if 18 <= size < len(data) - i + 8 and data[i + size - 8: i + size - 8 + 2] != b'': 
                spans.append((i, i + size - 8)); pos = i + size - 8; continue
        return None            # unexpected layout: caller falls back to the sequential reader

def joined(stored):
    """all decoded gzip members of one partition as ONE buffer (records can straddle member boundaries).
    Large partitions are inflated by a thread pool (zlib releases the GIL); falls back to sequential on any inconsistency."""
    if len(stored) > 4_000_000 and not os.environ.get('RVT_NOPAR'):
        try:
            data = strip_pages(stored); spans = _member_spans(data)
            if spans:
                from concurrent.futures import ThreadPoolExecutor
                def inf(sp):
                    d = zlib.decompressobj(-15); out = bounded_inflate(d, data[sp[0] + 10: sp[1]])
                    if len(d.unused_data) > 8: raise ValueError('span mismatch')
                    return out
                with ThreadPoolExecutor(min(8, os.cpu_count() or 1)) as ex: outs = list(ex.map(inf, spans))
                res = b''.join(outs)
                return res
        except Exception: pass
    return b''.join(segments(stored))

def clean_strings(buf, base_off=0):
    """Length-prefixed UTF-16 strings (u32 nchars + chars): exact boundaries, no fragments."""
    for m in PR.finditer(buf):
        s = m.start()
        if s < 4: continue
        L = struct.unpack_from('<I', buf, s - 4)[0]; run = (m.end() - s) // 2
        if 3 <= L <= run and L <= 200:
            yield buf[s:s + 2 * L].decode('utf-16le')

def clean(l):
    return ''.join(c for c in l if c.isprintable()).strip()

def basic_info(o):
    b = o.openstream('BasicFileInfo').read(); i = b.find('Worksharing'.encode('utf-16le'))
    if i < 0:   # old layout: text starts after a few header bytes
        t = b.decode('utf-16le', 'ignore')
        return [clean(l) for l in re.split(r'[\r\n]+', t) if re.search(r'(Build|Format|Worksharing|Path|Username|Locale)', l)]
    return [clean(l) for l in b[i:].decode('utf-16le', 'ignore').splitlines() if l.strip()]

def run(path, max_strings=30000):
    out = []; add = out.append; res = {}
    o = olefile.OleFileIO(path)
    names = ['/'.join(e) for e in o.listdir(streams=True)]
    add(f'# Revit file: {os.path.basename(path)}')
    try:
        info = ES.build_info(o); res['info'] = info
        add(f"Revit version: {info.get('revit')}  format: {info.get('format')}  build: {info.get('build')}")
        for l in basic_info(o):
            if not re.search(r'(GUID|Identity|Author:|ClientAppName|IsSingleUser)', l): add(l)
    except Exception as e: add(f'[basic info failed: {e}]')
    try:
        if 'ProjectInformation' in names:
            z = zipfile.ZipFile(io.BytesIO(o.openstream('ProjectInformation').read()))
            x = z.read(z.namelist()[0]).decode('utf-8', 'replace')
            t = re.search(r'<title>([^<]+)', x)
            if t: add('Project title: ' + t.group(1))
    except Exception as e: add(f'[project information failed: {e}]')
    try:
        if 'TransmissionData' in names:
            t = o.openstream('TransmissionData').read().decode('utf-16le', 'ignore')
            for p in sorted(set(re.findall(r'<LastSavedAbsolutePath>([^<]+)', t))): add('External reference: ' + p)
    except Exception: pass
    try:
        pre, dit, _ = inflate_stream(o.openstream('Global/DocumentIncrementTable').read())
        eds = collections.Counter(m.group().decode('utf-16le') for m in PR.finditer(dit))
        users = [u for u, n in eds.most_common() if re.search(r'[A-Za-z]{3}', u)]
        if users: add('Editors: ' + ', '.join(users[:30]))
    except Exception: pass

    # schema prior for sheet-name offset
    prior = None; idsize = 4
    try:
        pre, fm, _ = inflate_stream(o.openstream('Formats/Latest').read())
        cls, variant = fp.parse(fm)
        classes = [{'name': c['name'], 'parent_tag': c['parent'] & 0x7fff,
                    'fields': [{'name': f['name'], 'type': ES.tname(f['types'], f), 'ref_tag': (f['ref'] & 0x7fff) if 'ref' in f else None} for f in c['fields']]}
                   for c in cls]
        idsize = 8 if int(res['info'].get('format') or res['info'].get('revit') or 0) >= 2024 else 4
        prior = RE.expected_gap(classes, idsize)
        add(f'Schema: {len(cls)} classes')
    except Exception as e: add(f'[schema failed: {e}]')

    structured = False
    try:
        import rvt_entities as RE2
        ent = RE2.parse(path); res['entities'] = {k: (len(v) if hasattr(v, '__len__') else v) for k, v in ent.items()}
        res['entity_rows'] = {k: ent[k] for k in ('levels', 'rooms', 'views', 'sheets', 'quantities', 'materials', 'families', 'types', 'phases') if k in ent}   # row data for the query layer (additive)
        add(f"Entities: {len(ent['levels'])} levels, {len(ent['grids'])} grids, {len(ent['rooms'])} rooms/spaces/areas, {len(ent['views'])} views, {len(ent['sheets'])} sheets")
        if ent['counts']:
            res['category_counts'] = {str(k): v for k, v in ent['counts'].items()}  # full table for the JSON API/catalog (the text line keeps the top 40)
            add('Elements by category: ' + ', '.join(f'{k} {v}' for k, v in list(ent['counts'].items())[:40]))
        try:
            import rvt_uid; _u = rvt_uid.unique_ids(path)
        except Exception: _u = {}
        import ifcguid as _ig
        def _ids(i): return (f"  [UniqueId {_u[i]} IfcGUID {_ig.from_unique(_u[i])}]" if i in _u else '')
        if ent['levels']:
            add('Levels:')
            for l in ent['levels']:
                e = l['elevation_ft']; add(f"  Level {l['name']}" + (f"  elevation {e:.3f} ft ({e * 0.3048:.3f} m)" if e is not None else '') + _ids(l['id']))
        if ent.get('quantities'): add('Quantities (modelled length): ' + '; '.join(f"{k} {v['count']} items, {v['length_m']:.1f} m" for k, v in ent['quantities'].items()))
        if ent['grids']: add('Grids: ' + ', '.join(ent['grids']))
        if ent['rooms']:
            add('Rooms, spaces and areas:')
            for r in sorted(ent['rooms'], key=lambda r: (r['kind'], str(r['number']))): add(f"  {r['kind']} {r['number']} {r['name']}" + (f"  (level {r['level']})" if r['level'] else '') + _ids(r['id']))
        if ent['sheets']:
            add(f"Sheets ({len(ent['sheets'])}):")
            for sh in ent['sheets']: add(f"  Sheet {sh['number']} - {sh['name']}" + (f"  (issued {sh['issue_date']})" if sh.get('issue_date') else '') + (f"  views: {', '.join(sh['views'])}" if sh.get('views') else '') + _ids(sh['id']))
            res['sheets'] = [{'number': sh['number'], 'name': sh['name']} for sh in ent['sheets']]
        vv = [v for v in ent['views'] if not v['template'] and v['name'] != '???']
        if vv:
            add(f'Views ({len(vv)}):')
            for v in vv: add(f"  {v['class'].replace('DBView', '')} {v['name']}")
        if ent['phases']: add('Phases: ' + ', '.join(p for p in ent['phases'] if p))
        if ent['families']: add(f"Families ({len(ent['families'])}): " + '; '.join(ent['families']))
        if ent['types']: add(f"Types ({len(ent['types'])}): " + '; '.join(ent['types']))
        if ent['materials']: add(f"Materials ({len(ent['materials'])}): " + '; '.join(ent['materials']))
        if ent['params']: add(f"Parameters ({len(ent['params'])}): " + '; '.join(ent['params']))
        if ent['textnotes']:
            add(f"Text notes ({len(ent['textnotes'])}):")
            for t in ent['textnotes'][:5000]: add('  ' + t.replace('\n', ' / '))
        structured = True
    except Exception as e: add(f'[entity extraction failed, falling back to string scan: {e}]')
    if structured and '--strings' not in sys.argv: return out, res

    strings = collections.Counter(); hits = []
    try:
        tail = b''
        for pn in [n for n in names if n.startswith('Partitions/')]:
            tail = b''
            for chunk in segments(o.openstream(pn).read()):
                buf = tail + chunk
                for q, seven in RE._chains(buf) + [c for c in RE._chains_dated(buf) if c[0] not in {x[0] for x in RE._chains(buf)}]:
                    if seven[0].strip(): hits.append((pn, q, seven, RE._strings_before(buf, q)))
                if len(strings) < max_strings * 3:
                    for s in clean_strings(buf): strings[s] += 1
                tail = chunk[-2048:]
    except Exception as e: add(f'[partitions failed: {e}]')

    # sheets
    try:
        hist = collections.Counter()
        for _, _, _, cand in hits:
            for g, t in set(cand):
                if 120 <= g <= 400: hist[g] += 1
        gap = None
        if hist:
            g, n = hist.most_common(1)[0]
            if n >= 3 or prior is None: gap = g
            else:
                near = [g2 for g2 in hist if abs(g2 - prior) <= 80]
                gap = min(near, key=lambda g2: abs(g2 - prior)) if near else g
        seen = set(); sheets = []
        for pn, q, seven, cand in hits:
            name = next((t for g, t in cand if g == gap), '') if gap else ''
            k = (seven[0], name)
            if k in seen: continue
            if not name and not seven[2].strip() and not seven[6].strip(): continue   # placeholder, not a real sheet
            seen.add(k); sheets.append({'number': seven[0], 'name': name, 'date': seven[1], 'drawn_by': seven[2], 'issue_date': seven[6]})
        res['sheets'] = sheets
        if sheets:
            add(f'Sheets ({len(sheets)}):')
            for s in sorted(sheets, key=lambda s: s['number']): add(f"  Sheet {s['number']} - {s['name']}" + (f"  (issued {s['issue_date']})" if s['issue_date'] else ''))
    except Exception as e: add(f'[sheets failed: {e}]')

    # names / text
    try:
        keep = []
        for s, n in strings.most_common():
            s2 = s.strip()
            if len(s2) < 3 or s2 in SKIP_EXACT or NOISE.match(s2): continue
            if not re.search(r'[A-Za-z]{2}', s2): continue
            keep.append(s2)
            if len(keep) >= max_strings: break
        res['strings'] = len(keep)
        add(f'Names and text ({len(keep)}):')
        out.extend(keep)
    except Exception as e: add(f'[strings failed: {e}]')
    return out, res

def _cache_key(path):
    import hashlib
    st = os.stat(path); here = os.path.dirname(os.path.abspath(__file__))
    import glob; ver = ''.join(str(int(os.path.getmtime(m))) for m in sorted(glob.glob(os.path.join(here, '*.py')) + glob.glob(os.path.join(here, '*.so')) + glob.glob(os.path.join(here, 'rvt_core*'))))
    return hashlib.sha1(('%s|%d|%d|%d|%d|%s' % (os.path.abspath(path), st.st_size, st.st_mtime_ns, st.st_ino, st.st_ctime_ns, ver)).encode()).hexdigest()

if __name__ == '__main__':
    import collections
    ap = sys.argv[1:]
    def _opt(name):                      # --name=V or --name V (removed from ap)
        global ap
        v = None; o = []; i = 0
        while i < len(ap):
            if ap[i].startswith(name + '='): v = float(ap[i].split('=', 1)[1])
            elif ap[i] == name and i + 1 < len(ap): v = float(ap[i + 1]); i += 1
            else: o.append(ap[i])
            i += 1
        ap = o; return v
    _timeout, _maxmem = _opt('--timeout'), _opt('--max-mem')      # seconds / MB; exceeded -> message on stderr, nothing on stdout, exit 4
    if not ap: print(__doc__); sys.exit(2)
    if '--jsonl' in ap:              # batch: one JSON line per file (schema_version 1), each file in its own child so limits/crashes stay per file
        import json, subprocess, time
        rest = [a for a in ap if a != '--jsonl']
        flags = [a for a in rest if a.startswith('--')]; files = [a for a in rest if not a.startswith('--')]
        worst = 0
        for f in files:
            t0 = time.time()
            try:
                r = subprocess.run([sys.executable, os.path.abspath(__file__), f] + flags + ([] if _timeout is None else ['--timeout=%g' % _timeout]) + ([] if _maxmem is None else ['--max-mem=%g' % _maxmem]),
                                   capture_output=True, text=True, errors='replace')
                rc, out, err = r.returncode, r.stdout, r.stderr.strip()
            except Exception as ex:
                rc, out, err = 4, '', repr(ex)
            st = {0: 'ok', 3: 'partial', 2: 'unsupported'}.get(rc, 'error')
            print(json.dumps(collections.OrderedDict(file=f, schema_version=1, status=st, errors=[err] if err else [], exit=rc,
                  size=os.path.getsize(f) if os.path.exists(f) else None, seconds=round(time.time() - t0, 3), text=out), ensure_ascii=False, separators=(',', ':')), flush=True)
            worst = max(worst, rc if rc != 0 else 0)
        sys.exit(worst)
    if _maxmem:
        import resource; resource.setrlimit(resource.RLIMIT_AS, (int(_maxmem * 2 ** 20), resource.getrlimit(resource.RLIMIT_AS)[1]))
    if _timeout:
        import signal
        def _alarm(*_): print('rvt2text: timeout after %gs' % _timeout, file=sys.stderr); os._exit(4)
        signal.signal(signal.SIGALRM, _alarm); signal.setitimer(signal.ITIMER_REAL, _timeout)
    ms = int(ap[ap.index('--max-strings') + 1]) if '--max-strings' in ap else 30000
    cf = None
    if not os.environ.get('RVT_NOCACHE') and '--strings' not in ap:
        try:
            cd = os.path.expanduser('~/.cache/rvt2text'); os.makedirs(cd, exist_ok=True); cf = os.path.join(cd, _cache_key(ap[0]) + '.txt')
            if os.path.exists(cf): sys.stdout.write(open(cf, encoding='utf-8').read()); sys.exit(0)
        except SystemExit: raise
        except Exception: cf = None
    try:
        lines, res = run(ap[0], ms)
    except MemoryError:
        print(f'rvt2text: memory cap exceeded reading {ap[0]}', file=sys.stderr); sys.exit(4)
    except Exception as e:
        print(f'rvt2text: cannot read {ap[0]}: {e}', file=sys.stderr); sys.exit(1 if isinstance(e, (FileNotFoundError, PermissionError, IsADirectoryError)) else 4)   # I/O error 1, corrupt/not RVT 4
    txt = '\n'.join(lines) + '\n'
    if cf:
        try:
            tmp = cf + '.%d.tmp' % os.getpid(); open(tmp, 'w', encoding='utf-8').write(txt); os.replace(tmp, cf)
        except Exception: pass
    sys.stdout.write(txt); sys.stdout.flush()
    if (_timeout or _maxmem) and any(l.startswith('[') and ' failed' in l for l in lines): sys.exit(3)   # partial output (e.g. stages died under the memory cap): documented exit 3, only with the new limit flags
