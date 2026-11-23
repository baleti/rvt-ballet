"""rvt_revit_duptype.py YEAR OUTDIR FILE...: open FILE in the offline Revit VM, Duplicate element types RVT_DUP_IDS (comma list, env) with the real Revit API, SaveAs (or, with RVT_DUP_INPLACE=1, an incremental Save of a copy), copy out (a Revit-made twin for record/registry diffs; c5x-opusdiag 2026-11-22)."""
import sys, os
sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab/campaign'))
import guest
year = int(sys.argv[1]); outd = sys.argv[2]; os.makedirs(outd, exist_ok=True)
with guest.vmlock():
    for i, f in enumerate(sys.argv[3:]):
        base = 'rs%d_%s' % (i, os.path.basename(f)); ok = False
        for att in range(5):
            port = guest.fresh(year)
            if not port: print('no Revit port, attempt', att + 1, flush=True); continue
            guest.put(f, 'C:/wl/' + base)
            cs = open(os.path.expanduser('~/src/rvt-ballet/tools/rvt_revit_duptype.cs')).read().replace('__FILE__', 'C:/wl/' + base).replace('__OUT__', 'C:/wl/out_' + base).replace('__INPLACE__', os.environ.get('RVT_DUP_INPLACE', '0')).replace('__IDS__', os.environ.get('RVT_DUP_IDS', ''))
            out = guest.run_job(year, port, cs, 'rduptype%d' % i, 300)
            print('GUEST_OUT', out[-900:].replace('\r','')); print(base, [l for l in out.replace('\r', '').splitlines() if l.startswith('RESULT')][:1], flush=True)
            if 'RESULT ok' in out:
                ok = bool(guest.get('C:/wl/out_' + base, os.path.join(outd, 'revit_duptype_%d_%s' % (year, os.path.basename(f))), timeout=900)); print('copy-out', 'ok' if ok else 'FAILED (file not copied)', flush=True)
            guest.down(year); break
