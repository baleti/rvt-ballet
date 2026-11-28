"""sheet_oracle_compare.py ORACLE_DIR SOURCE.rvt [--ours DIR] [--only S102,S600] [--render-only|--no-render]
Ground truth = Revit's own export of every sheet made in the offline VM by rvt-ballet tools/rvt_sheet_pdf_oracle.py
(ORACLE_DIR/sheets.json + S<id>.pdf for Revit 2022+, S<id>.png 150 dpi for 2020/2021).
For each sheet: render ours (rvt-sheets pdf SOURCE OURS/S<id>.pdf NUMBER, skipped when it exists), then the strict metric of tools/pdf_strict.py
(ink P/R at 150 dpi, 0.25 mm, words within 2.8 pt; PNG oracles: ink only) plus diagnostics: best global shift (+-12 px) and P/R after that shift,
page sizes. One JSON row per sheet on stdout and in ORACLE_DIR/../compare.jsonl."""
import sys, os, json, subprocess, time
import numpy as np, pymupdf
from scipy.ndimage import binary_dilation
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import pdf_strict
CODE = subprocess.run(['git', '-C', os.path.dirname(HERE), 'describe', '--always', '--dirty'], capture_output=True, text=True).stdout.strip()      # rvt-sheets commit the row was measured with
VIS = os.environ.get('RVT_WORDS_VISIBLE', '1') == '1'      # count only words with ink under them (Revit's PDF text layer keeps text a viewport clips away)


def pdf_time(fn):
    """local export time of a Revit PDF ('YYYY-mm-dd HH:MM:SS' from its creationDate), so our sheet date stamps print the day and AM / PM
    Revit's did (a pass rendered after midnight lost the 'PM' word on every stamped sheet); '' for PNG oracles or no date"""
    if not fn.endswith('.pdf'): return ''
    try: md = pymupdf.open(fn).metadata; c = (md.get('modDate') if os.environ.get('RVT_STAMP_MODDATE', '1') == '1' else '') or md.get('creationDate') or ''
    except Exception: return ''          # modDate: Revit's printed stamp second equals it on 128 of 161 PDF oracles (creationDate: 33; stamp is 0..127 s later)
    c = c[2:] if c.startswith('D:') else c
    if len(c) < 14 or not c[:14].isdigit(): return ''
    return '%s-%s-%s %s:%s:%s' % (c[0:4], c[4:6], c[6:8], c[8:10], c[10:12], c[12:14])
DPI = 150; K = int(round(pdf_strict.TOL / 25.4 * DPI)); ST = np.ones((2 * K + 1, 2 * K + 1), bool)

def png_mask(f):
    pm = pymupdf.Pixmap(f)
    if pm.n != 1: pm = pymupdf.Pixmap(pymupdf.csGRAY, pm)
    return np.frombuffer(pm.samples, np.uint8).reshape(pm.h, pm.w) < 200

def pr(A, B):
    h = min(A.shape[0], B.shape[0]); w = min(A.shape[1], B.shape[1]); A = A[:h, :w]; B = B[:h, :w]
    return (A & binary_dilation(B, ST)).sum() / max(A.sum(), 1), (B & binary_dilation(A, ST)).sum() / max(B.sum(), 1)

def best_shift(A, B, r=12):
    """global translation of OURS that maximises overlap with Revit (coarse: on 2x downsampled masks, then refined at full res)"""
    h = min(A.shape[0], B.shape[0]); w = min(A.shape[1], B.shape[1]); A = A[:h, :w]; B = B[:h, :w]; Bd = binary_dilation(B, ST)
    best = (-1, 0, 0)
    for dy in range(-r, r + 1, 2):
        for dx in range(-r, r + 1, 2):
            s = (np.roll(A, (dy, dx), (0, 1)) & Bd).sum()
            if s > best[0]: best = (s, dy, dx)
    _, y0, x0 = best
    for dy in range(y0 - 1, y0 + 2):
        for dx in range(x0 - 1, x0 + 2):
            s = (np.roll(A, (dy, dx), (0, 1)) & Bd).sum()
            if s > best[0]: best = (s, dy, dx)
    _, dy, dx = best; Ps, Rs = pr(np.roll(A, (dy, dx), (0, 1)), B)
    return dx, dy, Ps, Rs

def main(argv):
    od = os.path.abspath(argv[0]); src = argv[1]
    ours = os.path.join(os.path.dirname(od), '..', 'ours', os.path.basename(od))
    if '--ours' in argv: ours = argv[argv.index('--ours') + 1]
    only = set(argv[argv.index('--only') + 1].split(',')) if '--only' in argv else None
    ours = os.path.abspath(ours); os.makedirs(ours, exist_ok=True)
    meta = json.load(open(os.path.join(od, 'sheets.json'), encoding='utf-8-sig'))
    cmp_log = os.path.join(os.path.dirname(od), 'compare.jsonl')
    for s in meta['sheets']:
        sid = s['id']; num = s['number']
        if only and num not in only and ('S%d' % sid) not in only: continue
        ref = [os.path.join(od, 'S%d.%s' % (sid, e)) for e in ('pdf', 'png')]; ref = [f for f in ref if os.path.exists(f)]
        row = {'ts': time.strftime('%Y-%m-%d %H:%M:%S'), 'code': CODE, 'oracle': os.path.basename(od), 'sheet_id': sid, 'number': num, 'name': s['name'], 'revit': meta.get('revit')}
        if not ref: row['error'] = 'no Revit export (%s)' % s.get('export_error'); print(json.dumps(row), flush=True); continue
        mine = os.path.join(ours, 'S%d.pdf' % sid)
        if not os.path.exists(mine) and '--no-render' not in argv:
            t0 = time.time()
            for _try in range(2):          # headless Chromium sometimes produces no PDF when another browser runs at the same time: one retry
                r = subprocess.run([os.path.join(HERE, '..', 'rvt-sheets'), 'pdf', src, mine, num], capture_output=True, text=True, errors='replace', env=dict(os.environ, RVT_SHEETS_NOW=pdf_time(ref[0]), RVT_BROWSER=os.environ.get('RVT_BROWSER', os.path.expanduser('~/.local/bin/chromium'))))
                if r.returncode == 0 and os.path.exists(mine): break
            row['render_s'] = round(time.time() - t0, 1)
            if r.returncode != 0 or not os.path.exists(mine): row['error'] = 'render failed: ' + (r.stderr or r.stdout)[-300:]; print(json.dumps(row), flush=True); open(cmp_log, 'a').write(json.dumps(row) + '\n'); continue
        if '--render-only' in argv: continue
        a = pymupdf.open(mine)[0]; A = pdf_strict.mask(a)
        if ref[0].endswith('.pdf'):
            P, R, hit, nr, no, aw, ah, bw, bh = pdf_strict.meas(mine, ref[0], visible_only=VIS); B = pdf_strict.mask(pymupdf.open(ref[0])[0])
            row['words_rule'] = 'visible' if VIS else 'all'
            row.update(P=P, R=R, words_hit=hit, words_revit=nr, words_ours=no, page_ours=[round(aw, 1), round(ah, 1)], page_revit=[round(bw, 1), round(bh, 1)])
        else:
            B = png_mask(ref[0]); P, R = pr(A, B)
            row.update(P=round(P, 3), R=round(R, 3), px_ours=list(A.shape[::-1]), px_revit=list(B.shape[::-1]), ref='png150')
        dx, dy, Ps, Rs = best_shift(A, B); row.update(shift_px=[dx, dy], P_shift=round(Ps, 3), R_shift=round(Rs, 3), ink_ours=int(A.sum()), ink_revit=int(B.sum()))
        row['identical'] = bool(row['P'] >= .99 and row['R'] >= .99 and (row.get('words_revit') is None or row['words_hit'] == row['words_revit'] == row['words_ours']) and all(abs(u - v) <= 1.0 for u, v in zip(row.get('page_ours', row.get('px_ours', [])), row.get('page_revit', row.get('px_revit', [])))))
        print(json.dumps(row), flush=True); open(cmp_log, 'a').write(json.dumps(row) + '\n')
if __name__ == '__main__': main(sys.argv[1:])
