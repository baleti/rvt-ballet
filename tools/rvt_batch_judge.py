#!/usr/bin/env python3
"""rvt_batch_judge.py MANIFEST.tsv [--chunk N]  (c3x-opusjudge): BATCH screen judge. ONE lane lock, ONE warm Revit per year, ONE guest job per chunk of files.
--control GOOD.rvt appends a known-good file to every chunk (must be the SAME Revit year as the manifest files; use one manifest per year) (health check; a failing control is reported as HEALTH).
MANIFEST: YEAR<TAB>FILE<TAB>NAME per line (# comments ok). Verdict per file: PASS = opens (audit open + close), FAIL = rejected (exception text), INFRA = no result.
Same semantics as rvt_judge1.py with RVT_JUDGE1_SCREEN=1 (not a replacement for the full judge: no readback), but no per-file job dispatch/sha round trips.
One row per file appended to ~/demo-state/rvt-edit/judge1-screen.jsonl (judge='batch') as soon as its chunk returns; chunks are small so a crash loses little.
Autodesk samples / synthetic only; Revit VM offline."""
import sys, os, re, json, time, hashlib
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab/campaign'))
CSF = os.path.join(H, 'rvt_batch_screen.cs')
LEDGER = os.path.expanduser(os.environ.get('RVT_JUDGE1_SCREEN_LEDGER', '~/demo-state/rvt-edit/judge1-screen.jsonl'))

def sha(f):
    h = hashlib.sha256()
    with open(f, 'rb') as fh:
        for b in iter(lambda: fh.read(1 << 20), b''): h.update(b)
    return h.hexdigest().upper()

def parse_rows(txt):
    rows = {}
    for l in txt.splitlines():
        p = l.split('\t')
        if p[0] == 'ROW' and len(p) >= 4: rows[p[1]] = (p[2], p[3], p[4] if len(p) > 4 else '')
    return rows

def row_verdict(st, txt):
    if 'Try changing the file' in txt: return 'INFRA', 'wrong file extension for the document kind (Revit: %s); not a file verdict' % txt[:160]      # 2026-11-22: .rte content named .rvt
    bad = [d for d in re.findall(r'DIALOG (\S+?);', txt) if d != 'Dialog_Revit_DocWarnDialog']
    if st == 'ok' and not bad and 'FAILURE Error' not in txt: return 'PASS', 'opens (audit open + close; no readback)' + (' [warnings dialog]' if 'DocWarnDialog' in txt else '')
    return 'FAIL', 'rejected/dialog: ' + txt[:220]

def open_flake(why):
    """FAIL text from Revit's generic 'Serious Error' dialog or OperationCanceled (observed non-deterministic on identical 2026 bytes), not a CorruptModel/CArchive/ModificationForbidden rejection"""
    return ('TaskDialog_Serious_Error_Occurred' in why or 'OperationCanceled' in why) and not re.search(r'CorruptModel|CArchive|ModificationForbidden', why)

def run_chunk(guest, year, chunk, wd, ci):
    """chunk: [(name, path, sha)] -> {name: (verdict, why, open_ms, sec)}. Files are put once, the guest copy is verified with ONE hash call."""
    tag = 'bj%d_%d' % (os.getpid(), ci); gd = 'C:/wl/batch_%s' % tag; t0 = time.time()
    guest.gssh("New-Item -ItemType Directory -Force '%s' | Out-Null" % gd, 60)
    lst = []; names = {}
    for i, (name, path, hs) in enumerate(chunk):
        gn = '%s/f%d%s' % (gd, i, os.path.splitext(path)[1]); guest.put(path, gn, 900); lst.append('%s\t%s' % (name, gn)); names[gn.split('/')[-1]] = (name, hs)
    t_put = time.time() - t0
    r = guest.gssh("Get-ChildItem '%s' | ForEach-Object { $_.Name + ' ' + (Get-FileHash -Algorithm SHA256 $_.FullName).Hash }" % gd, 900)
    gh = dict(l.split() for l in (getattr(r, 'stdout', r) or '').splitlines() if len(l.split()) == 2)
    bad = [names[k][0] for k, v in names.items() if gh.get(k, '').upper() != v[1]]
    if bad: return {n: ('INFRA', 'transfer hash mismatch', 0, 0) for n, _, _ in chunk}
    lf = os.path.join(wd, tag + '_list.txt'); open(lf, 'w').write('\n'.join(lst) + '\n'); guest.put(lf, gd + '/list.txt', 60)
    cs = open(CSF).read().replace('__LIST__', (gd + '/list.txt').replace('/', '\\')).replace('__TAG__', tag)
    port = guest.fresh(year)
    if not port: return {n: ('INFRA', 'no Revit port', 0, 0) for n, _, _ in chunk}
    t1 = time.time(); con = guest.run_job(year, port, cs, tag, int(os.environ.get('RVT_BATCH_TIMEOUT', str(300 + 120 * len(chunk)))))
    t_job = time.time() - t1; rf = os.path.join(wd, tag + '_batch.txt')
    if os.path.exists(rf): os.remove(rf)
    guest.get('C:/wl/out/%s_batch.txt' % tag, rf, 600)
    try: guest.gssh("Remove-Item -Recurse -Force -EA 0 '%s','C:/wl/out/%s_batch.txt','C:/wl/job_%s.cs'" % (gd, tag, tag), 120)
    except Exception: pass
    rows = parse_rows(open(rf, errors='replace').read()) if os.path.exists(rf) else {}
    out = {}; per = (time.time() - t0) / max(1, len(chunk))
    for name, _, _ in chunk:
        if name in rows:
            st, ms, txt = rows[name]; v, why = row_verdict(st, txt); out[name] = (v, why, ms, per)
        else: out[name] = ('INFRA', 'no row (job died; console %s)' % (con or '')[:80].replace('\n', ' '), 0, per)
    print('CHUNK year=%d files=%d put=%.0fs job=%.0fs total=%.0fs' % (year, len(chunk), t_put, t_job, time.time() - t0), flush=True)
    if any(v[0] == 'INFRA' for v in out.values()) or any(v[0] == 'FAIL' for v in out.values()): guest.down(year)   # health: fresh Revit after any failure/infra, so one bad file cannot poison the next
    return out

def main(argv):
    chunk_n = 10
    if '--chunk' in argv: i = argv.index('--chunk'); chunk_n = int(argv[i + 1]); del argv[i:i + 2]
    ctl = None
    if '--control' in argv: i = argv.index('--control'); ctl = os.path.abspath(argv[i + 1]); del argv[i:i + 2]
    man = [l.rstrip('\n').split('\t') for l in open(argv[0]) if l.strip() and not l.startswith('#')]
    wd = os.path.expanduser('~/c3x-opusjudge-work/b%d' % time.time()); os.makedirs(wd, exist_ok=True)
    import guest
    os.environ.setdefault('RVT_WARM', '1')
    items = {}
    for l in man: y = int(l[0]); items.setdefault(y, []).append((l[2] if len(l) > 2 else os.path.basename(l[1]).rsplit('.', 1)[0], os.path.abspath(l[1]), sha(l[1])))
    tot = {'PASS': 0, 'FAIL': 0, 'INFRA': 0}; t_enq = time.time()
    with guest.vmlock():
        print('LOCK lane=%s wait=%.0fs' % (os.path.basename(guest.RD.rstrip('/')), time.time() - t_enq), flush=True); t_acq = time.time()
        for year, lst in sorted(items.items()):
            for ci in range(0, len(lst), chunk_n):
                ch = lst[ci:ci + chunk_n] + ([('_control', ctl, sha(ctl))] if ctl else []); res = run_chunk(guest, year, ch, wd, ci)
                fl = [x for x in ch if res[x[0]][0] == 'FAIL' and open_flake(res[x[0]][1])]
                if fl:      # one re-open in the fresh Revit that run_chunk starts after any FAIL; a second flake stays FAIL
                    r2 = run_chunk(guest, year, fl, wd, 100000 + ci)
                    for name, _, _ in fl:
                        v2, w2, ms2, s2 = r2[name]; res[name] = (v2, w2 + ' [first open flaked (Serious Error/OperationCanceled), this is the re-open]', ms2, s2)
                for name, path, hs in ch:
                    v, why, ms, sec = res[name]
                    if name == '_control' and v != 'PASS': print('HEALTH control failed after chunk: Revit session suspect, verdicts of this chunk are INFRA-grade', v, why, flush=True)
                    tot[v] += 1
                    print('CASE', year, name, v, why, '[open %s ms, sec/file %.1f]' % (ms, sec), flush=True)
                    open(LEDGER, 'a').write(json.dumps({'ts': time.strftime('%Y-%m-%d %H:%M:%S'), 'year': year, 'name': name, 'out_sha': hs[:16].lower(), 'verdict': v, 'why': why[:300], 'sec': round(sec, 1), 'lane': os.path.basename(guest.RD.rstrip('/')), 'judge': 'batch'}) + '\n')
        print('LOCK held=%.0fs files=%d' % (time.time() - t_acq, len(man)), flush=True)
    print('BATCH', tot)
    return 0 if tot['FAIL'] == 0 and tot['INFRA'] == 0 else 1
if __name__ == '__main__': sys.exit(main(sys.argv[1:]))
