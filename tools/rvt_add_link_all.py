"""rvt_add_link_all.py SEED OUT --src SYMBOL_ID : duplicate an existing Revit link (symbol, instance, detail record = ids src..src+2). The three records may live in different partitions of the project; one rvt_add_link.py pass per partition, ids allocated once. Writes OUT only if every pass succeeds; SEED is never modified."""
import sys, os, subprocess, tempfile, argparse
ap = argparse.ArgumentParser(); ap.add_argument('seed'); ap.add_argument('out'); ap.add_argument('--src', type=int, required=True)
a = ap.parse_args()
HERE = os.path.dirname(os.path.abspath(__file__))
if os.path.realpath(a.seed) == os.path.realpath(a.out): sys.exit('REFUSED: output equals input')
sys.path.insert(0, '~/rvt-research/write-lab'); sys.path.insert(0, os.path.expanduser('~/rvt-research/edit-lab')); sys.path.insert(0, os.path.expanduser('~/rvt-research'))
os.environ['RVT_GEOM'] = '1'; os.environ['RVT_ADD_EDITENGINE'] = '1'
for k in ('HDR_SKIP', 'REC_SKIP', 'ITEM_SKIP'): os.environ[k] = '1'
import cfb, rvtgen_e as rvtgen
parts = sorted((n for n in cfb.CFB(open(a.seed, 'rb').read()).streams() if n.startswith('Partitions/')), key=lambda n: int(n.split('/')[1]))
where = {}; base = None
for pn in parts:
    os.environ['PART'] = pn; g = rvtgen.Gen(a.seed); base = max(base or 0, g.nextid)
    for k in (0, 1, 2):
        try: g.template(a.src + k); where.setdefault(pn, []).append(k)
        except IndexError: pass
found = sorted(set(k for v in where.values() for k in v))
dups = sorted(k for v in where.values() for k in v)
if found != [0, 1, 2]: sys.exit('REFUSED: link records %d..%d not all found in partitions (%s)' % (a.src, a.src + 2, where))
if dups != [0, 1, 2] and not os.environ.get('RVT_ADD_DUPCOPY'):
    sys.exit('REFUSED: link records have duplicate partition copies (%s); the new link would exist in one copy only (set RVT_ADD_DUPCOPY=1 for an experiment, unverified in Revit)' % where)
seen = set(); w2 = {}
for pn, mem in where.items():          # experiment: clone each member once, from the first partition that holds it
    m2 = [k for k in mem if k not in seen]; seen.update(m2)
    if m2: w2[pn] = m2
where = w2
print('partitions', where, 'base id', base)
for k in ('HDR_SKIP', 'REC_SKIP', 'ITEM_SKIP', 'RVT_ADD_EDITENGINE', 'RVT_GEOM', 'PART'): os.environ.pop(k, None)
tmpd = tempfile.mkdtemp(prefix='.addlink', dir=os.path.dirname(os.path.abspath(a.out))); cur = a.seed
try:
    for i, (pn, mem) in enumerate(where.items()):
        nxt = os.path.join(tmpd, 'p%d.rvt' % i)
        r = subprocess.run([sys.executable, os.path.join(HERE, 'rvt_add_link.py'), cur, nxt, '--src', str(a.src), '--base', str(base), '--members', ''.join(map(str, mem))], capture_output=True, text=True)
        print(r.stdout[-600:], r.stderr[-400:])
        if r.returncode or not os.path.exists(nxt): sys.exit('REFUSED: pass %d (%s) failed; nothing written' % (i, pn))
        cur = nxt
    os.replace(cur, a.out); print('ok', a.out, 'new ids', base, base + 1, base + 2)
finally:
    import shutil; shutil.rmtree(tmpd, ignore_errors=True)
