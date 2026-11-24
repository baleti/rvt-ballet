#!/usr/bin/env python3
"""rvt_sheet_pdf_oracle.py MANIFEST.tsv [--out DIR] [--chunk N]  (c7x-opussheetpub): Revit's OWN sheet export as ground truth for the rvt-sheets renderer.
ONE lane lock, one Revit per year, ONE guest job per chunk (tools/rvt_sheet_pdf_oracle.cs). Per file: sheets.json (id, number, name, title block size,
viewports with view/scale/box, schedule instances) and one export per sheet: S<id>.pdf (Revit 2022+ PDFExportOptions: paper = sheet size, zoom 100,
colour, raster high, crop/ref planes/scope boxes hidden) or S<id>.png (Revit 2020/2021: no PDF API; 150 dpi ImageExportOptions).
Default ONE file per guest job: the guest add-in cancels any script after 280 s (2 Revit 2023 samples per job hit it; 12 Snowdon sheets take 60-75 s).
MANIFEST: YEAR<TAB>FILE<TAB>NAME (# comments ok). Output: OUT/<year>_<name>/ (default ~/c7x-sheetpub-work/oracle). Result rows appended to OUT/rows.jsonl.
Autodesk samples / synthetic only (outputs stay local); Revit VM offline. A file already in OUT with sheets.json is skipped (resumable)."""
import sys, os, re, json, time, hashlib, shutil
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab/campaign'))
CSF = os.path.join(H, 'rvt_sheet_pdf_oracle.cs')

def sha(f):
    h = hashlib.sha256()
    with open(f, 'rb') as fh:
        for b in iter(lambda: fh.read(1 << 20), b''): h.update(b)
    return h.hexdigest().upper()

def job_source(year, lst, tag):
    """the .cs for one Revit year: PDF block for 2022+, image block for 2020/2021; ElementId.Value from 2024 (IntegerValue removed in 2026)"""
    cs = open(CSF).read().replace('__LIST__', lst.replace('/', '\\')).replace('__TAG__', tag)
    pdf = int(year) >= 2022 and os.environ.get('RVT_SP_FORCE_IMG') != '1'      # RVT_SP_FORCE_IMG=1: 150 dpi PNG on any year (export-path comparisons)
    drop = ('/*IMG*/', '/*ENDIMG*/') if pdf else ('/*PDF*/', '/*ENDPDF*/')
    cs = re.sub(re.escape(drop[0]) + r'.*?' + re.escape(drop[1]), '', cs, flags=re.S)
    cs = cs.replace('__EXPORTER__', 'PDFExportOptions' if pdf else 'ImageExportOptions PNG 150dpi')
    if int(year) >= 2024: cs = cs.replace('.IntegerValue', '.Value')
    return cs

def parse_rows(txt):
    out = {}
    for l in txt.splitlines():
        p = l.split('\t')
        if p[0] == 'ROW' and len(p) >= 6: out[p[1]] = {'status': p[2], 'ms': int(p[3]), 'exported': int(p[4]), 'failed': int(p[5]), 'text': p[6] if len(p) > 6 else ''}
    return out

def run_chunk(guest, year, chunk, out, wd, ci):
    tag = 'sp%d_%d_%d' % (os.getpid(), year, ci); gd = 'C:/wl/sp_%s' % tag; t0 = time.time()
    guest.gssh("New-Item -ItemType Directory -Force '%s' | Out-Null" % gd, 60)
    lst = []; names = {}
    for i, (name, path, hs) in enumerate(chunk):
        gn = '%s/f%d%s' % (gd, i, os.path.splitext(path)[1].lower()); guest.put(path, gn, 900); lst.append('%s\t%s' % (name, gn)); names[gn.split('/')[-1]] = (name, hs)
    r = guest.gssh("Get-ChildItem '%s' | ForEach-Object { $_.Name + ' ' + (Get-FileHash -Algorithm SHA256 $_.FullName).Hash }" % gd, 900)
    gh = dict(l.split() for l in (getattr(r, 'stdout', r) or '').splitlines() if len(l.split()) == 2)
    if [k for k, v in names.items() if gh.get(k, '').upper() != v[1]]: return {n: {'status': 'INFRA', 'text': 'transfer hash mismatch'} for n, _, _ in chunk}
    lf = os.path.join(wd, tag + '_list.txt'); open(lf, 'w').write('\n'.join(lst) + '\n'); guest.put(lf, gd + '/list.txt', 60)
    port = guest.fresh(year)
    if not port: return {n: {'status': 'INFRA', 'text': 'no Revit port'} for n, _, _ in chunk}
    t1 = time.time()
    con = guest.run_job(year, port, job_source(year, gd + '/list.txt', tag), tag, int(os.environ.get('RVT_SP_TIMEOUT', str(600 + 400 * len(chunk)))))
    t_job = time.time() - t1
    gdst = os.path.join(wd, tag)
    if os.path.exists(gdst): shutil.rmtree(gdst)
    guest.get('C:/wl/out/%s' % tag, gdst, 1800)
    try: guest.gssh("Remove-Item -Recurse -Force -EA 0 '%s','C:/wl/out/%s','C:/wl/job_%s.cs'" % (gd, tag, tag), 120)
    except Exception: pass
    rf = os.path.join(gdst, 'rows.txt')
    rows = parse_rows(open(rf, errors='replace').read()) if os.path.exists(rf) else {}
    res = {}
    for name, path, hs in chunk:
        dst = os.path.join(out, '%d_%s' % (year, name))
        if os.path.isdir(os.path.join(gdst, name)):
            if os.path.exists(dst): shutil.rmtree(dst)
            shutil.move(os.path.join(gdst, name), dst)
        res[name] = rows.get(name, {'status': 'INFRA', 'text': 'no row (job died; console %s)' % (con or '')[:160].replace('\n', ' ')})
        res[name]['src_sha'] = hs[:16].lower()
    print('CHUNK year=%d files=%d job=%.0fs total=%.0fs' % (year, len(chunk), t_job, time.time() - t0), flush=True)
    if any(v['status'] != 'ok' for v in res.values()): guest.down(year)
    return res

def main(argv):
    chunk_n = 1; out = os.path.expanduser('~/c7x-sheetpub-work/oracle')
    if '--chunk' in argv: i = argv.index('--chunk'); chunk_n = int(argv[i + 1]); del argv[i:i + 2]
    if '--out' in argv: i = argv.index('--out'); out = os.path.abspath(argv[i + 1]); del argv[i:i + 2]
    os.makedirs(out, exist_ok=True); wd = os.path.join(out, '_work'); os.makedirs(wd, exist_ok=True)
    man = [l.rstrip('\n').split('\t') for l in open(argv[0]) if l.strip() and not l.startswith('#')]
    items = {}
    for l in man:
        y = int(l[0]); name = l[2] if len(l) > 2 else os.path.basename(l[1]).rsplit('.', 1)[0]
        if os.path.exists(os.path.join(out, '%d_%s' % (y, name), 'sheets.json')): print('SKIP', y, name, '(done)'); continue
        items.setdefault(y, []).append((name, os.path.abspath(l[1]), sha(l[1])))
    import guest
    os.environ.setdefault('RVT_WARM', '1')
    with guest.vmlock():
        print('LOCK lane=%s' % os.path.basename(guest.RD.rstrip('/')), flush=True)
        for year, lst in sorted(items.items()):
            for ci in range(0, len(lst), chunk_n):
                ch = lst[ci:ci + chunk_n]; res = run_chunk(guest, year, ch, out, wd, ci)
                for name, path, hs in ch:
                    r = res[name]; r.update({'ts': time.strftime('%Y-%m-%d %H:%M:%S'), 'year': year, 'name': name, 'lane': os.path.basename(guest.RD.rstrip('/'))})
                    print('FILE', year, name, r['status'], 'exported=%s failed=%s' % (r.get('exported'), r.get('failed')), r.get('text', '')[:200], flush=True)
                    open(os.path.join(out, 'rows.jsonl'), 'a').write(json.dumps(r) + '\n')
    return 0
if __name__ == '__main__': sys.exit(main(sys.argv[1:]))
