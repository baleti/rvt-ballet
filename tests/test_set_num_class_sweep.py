"""item 55 (c2x-rvtmatrix): set_num on numeric-looking parameters across element classes of a synthetic Autodesk 2024 file (private copy, SaveAs semantics).
Each trial must be REFUSED (EditError, nothing written) or read back with ONLY (eid, param) changed to the new value; anything else is DAMAGE (fails).
Env: SWEEP_FILE, SWEEP_PER_CLASS (params tried per class, default 3), SWEEP_LIMIT (classes). Skipped when the local file is absent."""
import os, sys, re, sqlite3, subprocess, tempfile, shutil, math
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, HERE)
for _p in ('~/rvt-research', '~/rvt-research/write-lab', '~/src/savegate'): sys.path.insert(0, os.path.expanduser(_p))
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
F = os.path.expanduser(os.environ.get('SWEEP_FILE', '~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte'))
if not os.path.exists(F): print('skip'); sys.exit(0)
from rvtballet import edit
T = tempfile.mkdtemp(dir=os.environ.get('TMPDIR'))
def conv(f, n):
    r = subprocess.run([os.path.join(HERE, 'rvt-ballet'), 'convert', f, os.path.join(T, n)], capture_output=True, text=True, timeout=900); assert r.returncode == 0, r.stderr[-200:]
    return {(r[0], r[1]): r[2] for r in sqlite3.connect(os.path.join(T, n, 'model.sqlite')).execute('select e.id, p.k, p.v from prm p join el e on e.i=p.i')}, sqlite3.connect(os.path.join(T, n, 'model.sqlite')).execute('select id, cls from el').fetchall()
base, els = conv(F, 'c0'); buf = open(F, 'rb').read()
isnum = lambda s: re.fullmatch(r'-?\d+(\.\d+)?', s or '') is not None
per = int(os.environ.get('SWEEP_PER_CLASS', '3')); lim = int(os.environ.get('SWEEP_LIMIT', '100000'))
cls_of = dict(els); trials = {}
for (e, k), v in sorted(base.items()):
    c = cls_of.get(e)
    if c is None or not isnum(v) or k in ('Mark', 'Comments'): continue
    t = trials.setdefault(c, {}); t.setdefault(e, [])
    if len(t) == 1 and len(t[e]) < per: t[e].append((k, v))
res = {'refused': 0, 'ok': 0, 'damage': 0}; n = 0
for c in sorted(trials)[:lim]:
    for e, ps in trials[c].items():
        for k, v in ps:
            kind = 'Int' if re.fullmatch(r'-?\d+', v) else 'Double'; nv = (int(v) + 1) if kind == 'Int' else float(v) + 1.0; n += 1
            try: out = edit.apply_full(buf, [edit.validate_op({'op': 'set_num', 'eid': e, 'param': k, 'value': nv, 'kind': kind})])[0]
            except edit.EditError: res['refused'] += 1; continue
            except Exception as ex: print('CRASH', c, e, k, type(ex).__name__, str(ex)[:80]); res['damage'] += 1; continue
            p = os.path.join(T, 'o.rvt'); open(p, 'wb').write(out); b, _ = conv(p, 'c1')
            d = {x for x in base.keys() | b.keys() if base.get(x) != b.get(x)}
            ok = d <= {(e, k)} and (not d or math.isclose(float(b[(e, k)]), nv, rel_tol=1e-9, abs_tol=1e-9))
            res['ok' if ok else 'damage'] += 1; print('OK' if ok else 'DAMAGE', c, e, k, v, '->', nv, sorted(d)[:3], flush=True)
print('trials', n, res); shutil.rmtree(T, ignore_errors=True); sys.exit(1 if res['damage'] else 0)
