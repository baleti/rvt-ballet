"""oracle_prerender.py ORACLE_DIR SOURCE.rvt: render every oracle sheet's SVG into the cache (RVT_SHEETS_CACHE) in ONE process (one decode),
each with RVT_SHEETS_NOW from that sheet's Revit PDF (as tools/sheet_oracle_compare.py sets it), so the per-sheet compare that follows only
prints cached SVGs (a per-sheet process re-decodes the model: ~4 min a Snowdon sheet under RVT_CORE_NOCACHE)"""
import sys, os, json, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE)); sys.path.insert(0, HERE)
from sheet_oracle_compare import pdf_time
od, src = sys.argv[1], os.path.abspath(sys.argv[2])
from rvtsheets.drawings import Model
m = Model(src, allow_stale=True)
if m._summary is None: m.decoder(); m._summary = m._make_summary()
have = {s['id'] for s in m._summary['sheets']}
for s in json.load(open(os.path.join(od, 'sheets.json')))['sheets']:
    ref = os.path.join(od, 'S%d.pdf' % s['id'])
    if s['id'] not in have: continue
    os.environ['RVT_SHEETS_NOW'] = pdf_time(ref) if os.path.exists(ref) else ''
    t0 = time.time()
    try: m.svg('sheet', s['id']); print('svg', s['number'], round(time.time() - t0, 1), flush=True)
    except Exception as e: print('FAIL', s['number'], repr(e)[:200], flush=True)
