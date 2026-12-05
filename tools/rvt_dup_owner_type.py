"""DUPLICATE an owner type (text type TextNoteAttributes, dimension type DimensionStyle: a type that owns private
CategoryElem/GStyleElem/FontElem sub-elements) of a Revit 2025 multi-partition project, writing a COPY.
usage: rvt_dup_owner_type.py SEED.rvt OUT.rvt TYPE_EID NEWNAME [--first-id N]   (Autodesk samples / synthetic only)
--first-id: default = the file's next-id counter. Revit then shifts its load-time generated block up by the ids we took (VM cases71/72:
new type present, 0 untouched differ; only the judge's id-set comparison reports it). For strict VM verdicts pass Revit's own next id
(max element id of the judge CONTROL readback + 1; cases73b/73c).

Recipe proven in the offline Revit 2025 VM (c3x-opusdiag, VM cases67, full readback incl. GetElement by id, 0 untouched differ):
  1. write-lab gen_cascade --supersede family+src: the type + every element of its deletion closure are cloned with new ids;
     the owning Family (absorbed set gains the new subs) and unchanged copies of the source type + subs are written as
     SUPERSEDING COPIES into the NEWEST element partition (Revit reads an element from the partition its row names);
  2. the Family's ElemTable row f1,f2 := the newest partition's episode (VM cases61/62: a row naming an episode whose partition
     lacks the copy drops the Family + its types; a copy without the row change is ignored by Revit).
Gates on the copy before it is renamed into place: header parents check, write-lab vcheck --seed must give RESULT PASS
(its superseding()/row rules encode the VM verdicts above), the reader must read the output back.
Revit 2024 single-partition files use the IN-PLACE variant (VM cases69b tc24n, 0/10154 untouched differ): the Family is patched
in its only partition, no row change, no new episode.
Revit 2026 MULTI-partition files (RENAME-UP variant, lab VM cases94 PASS on the 2026 Electrical sample, 0/13813 untouched differ): Revit's
own Duplicate renames the newest partition up by one (/41 -> /42) and re-points every row naming its episode to the new episode. Steps:
gen_cascade --part <highest partition> --supersede family+src+members; rvt_new_episode EP_RENAME_NEWEST=1 EP_BUMP_F1_FROM=<old episode>
EP_DIT_COUNT=<records written there>; Family row f1,f2 := new episode. Needs RVTBALLET_DUP_OWNER_TYPE_2026MP=1 as well until product
outputs pass the VM on two samples.
Revit 2023 single-partition files (W=4 ids) use the NEW-PARTITION variant (Revit twins q106/q107i; lab e37b VM cases108 PASS): an empty
Partitions/N+1 from rules, superseding copies of Family + members + source type there, a new save episode, Family row := new episode.
Needs RVTBALLET_DUP_OWNER_TYPE_2023=1 as well (the 2024 in-place layout on 2023 is unsafe: VM cases106).
OFF by default: RVTBALLET_DUP_OWNER_TYPE=1 enables it; Revit 2023 (extra opt-in), 2024 and 2026 (single partition, in place) and 2025 (multi-partition) only."""
import json, os, re, subprocess, sys, tempfile, argparse, shutil
WL = os.path.expanduser('~/rvt-research/write-lab'); HERE = os.path.dirname(os.path.abspath(__file__))
def refuse(msg): sys.exit('REFUSED: %s; nothing written' % msg)
import signal as _sig      # c3x-opusdiag 11-28: a SIGTERM (timeout, service stop) skipped the finally clause and left the dupown_* build dir behind
_sig.signal(_sig.SIGTERM, lambda *_: refuse('interrupted (SIGTERM)'))
def _pdeath():      # c3x-opusdiag 11-29 (queue 90): after kill -9 of this tool its build steps ran on as orphans (still writing the dupown_ dir 125 s later); the kernel now kills each step when we die
    import ctypes; ctypes.CDLL(None, use_errno=True).prctl(1, 9)      # PR_SET_PDEATHSIG = SIGKILL
    if os.getppid() == 1: os._exit(1)      # parent already gone before prctl took effect
def _run(*k, **kw): return subprocess.run(*k, preexec_fn=_pdeath, **kw)
ap = argparse.ArgumentParser(); ap.add_argument('seed'); ap.add_argument('out'); ap.add_argument('eid', type=int); ap.add_argument('name')
ap.add_argument('--first-id', type=int); a = ap.parse_args()
if os.environ.get('RVTBALLET_DUP_OWNER_TYPE') != '1': refuse('owner-type duplicate is experimental (set RVTBALLET_DUP_OWNER_TYPE=1)')
if os.path.lexists(a.out): refuse('output file already exists (or is a link)')      # lexists: a dangling symlink at OUT is refused up front, not after the build
if os.path.realpath(a.seed) == os.path.realpath(a.out): refuse('output path equals the input file; this tool writes a copy only')
sys.path[:0] = [WL, os.path.join(HERE, '..'), HERE]
import hashlib
def _seed_fp(p):      # c3x-opusdiag 11-28: the seed is read by several steps; a save to it during the build would mix two versions
    st = os.stat(p); h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
    return (st.st_size, st.st_mtime_ns, st.st_ino, h.hexdigest())
_fp0 = _seed_fp(a.seed)
import cfb as _cfb
try: yr = int(re.search(r'(20[12]\d)', bytes(_cfb.CFB(open(a.seed, 'rb').read()).streams()['BasicFileInfo'].data).decode('utf-16le', 'ignore')).group(1))
except Exception: refuse('cannot read the Revit version of the file')
if yr not in (2021, 2022, 2023, 2024, 2025, 2026): refuse('owner-type duplicate is modelled on Revit 2021-2026 only (this file is %d)' % yr)
from rvtballet import save as _sv, edit as _ed
_ws = _sv.worksharing_state(open(a.seed, 'rb').read())
if not (_ws or '').startswith('Not enabled'): refuse('workshared model (%r)' % (_ws,))
_ed._check_element_name(a.name)
# c3x-opusdiag 11-29 (queue 87): every VM-proven seed has groups but NO DesignOption element; superseding copies of a Family whose
# types/instances sit in an option set are untested -> refuse (fail closed: an unreadable count refuses too). The FAKE env can only ADD a refusal (test hook).
try:
    from rvtballet import fastquery as _fq
    _cc = _fq.scan(a.seed, counts=True).get('class_counts') or {}
except Exception as _x: refuse('cannot count element classes to check for design options (%s)' % str(_x)[:80])
_nopt = sum(v for k, v in _cc.items() if k in ('DesignOption', 'DesignOptionSet')) + (1 if os.environ.get('RVTBALLET_DUP_OWNER_TYPE_FAKE_OPTIONS') == '1' else 0)
if not _cc: refuse('no element classes could be read (design options cannot be checked)')
if _nopt: refuse('model has design options (%d DesignOption/DesignOptionSet elements): owner-type duplicate is not VM-proven with design options' % _nopt)
del _cc
# c3x-opusdiag 11-28: Revit refuses Duplicate onto an existing type name; neither this tool nor gen_cascade checked it. Real scope = types of
# one owning family; conservative: any type of the SAME class with that name (case-insensitive) refuses (false refusals only, never a duplicate)
try: _P = _sv._read_params(open(a.seed, 'rb').read())
except Exception as _x: refuse('cannot read type names to check uniqueness (%s)' % str(_x)[:80])
_me = _P.get(a.eid) if isinstance(_P.get(a.eid), dict) else None
if _me is None: refuse('element %d has no readable parameters (type name uniqueness cannot be checked)' % a.eid)
_taken = [e for e, d in _P.items() if isinstance(d, dict) and d.get('class') == _me.get('class') and str((d.get('params') or {}).get('Type Name', '')).casefold() == a.name.casefold()]
if _taken: refuse('a %s named %r already exists (element %d): Revit does not allow duplicate type names' % (_me.get('class'), a.name, _taken[0]))
del _P
import gen_fill_rules as R, rvtgen
newest = R.newest_element_partition(a.seed)
if not newest: refuse('no element partition found')
tr, where = rvtgen.row_partitions(a.seed)
if a.eid not in where: refuse('element %d not found' % a.eid)
inplace = len(R.header_partitions(a.seed)) == 1
# c3x-opusdiag 11-28: Revit 2026 single-partition files take the 2024 in-place layout (lab VM cases82/84 PASS on the HVAC + Plumbing samples);
# 2026 multi-partition saves MOVE the newest partition's content into a new one (Revit twin), not modelled -> refused
ren26 = yr == 2026 and not inplace
# c3x-opusdiag 12-05: Revit 2023 Duplicate on an edited Family = NEW partition N+1 (Family + its members + source type + the new records, superseding
# copies) + a new save episode (Revit twins q106/q107i, 2 samples). The in-place 2024 layout on 2023 is UNSAFE (VM cases106 p37: title block type
# 2295 lost its bbox, every offline gate passed). Lab e37b = this layout, VM cases108 PASS (0 of 10019 untouched differ). Extra opt-in until the
# product build itself has VM PASSes on several samples.
# c3x-opusdiag 12-05 (queue 124): Revit 2022 Duplicate writes the same new-partition layout (twin q113: /8 untouched, new /9 = 4 new ids + 13
# superseding copies); 2022 is enabled by its OWN opt-in until product outputs pass the VM there too.
new23 = yr in (2021, 2022, 2023)      # c3x-opusdiag 12-05: 2021 twin q113 = same layout (59331 -> 272906)
if new23 and os.environ.get('RVTBALLET_DUP_OWNER_TYPE_%d' % yr) != '1': refuse('Revit %d owner-type duplicate is experimental (set RVTBALLET_DUP_OWNER_TYPE_%d=1 as well)' % (yr, yr))
if new23 and not inplace: refuse('Revit %d file with %d element partitions: only the single-partition new-partition layout is modelled' % (yr, len(R.header_partitions(a.seed))))
# c3x-opusdiag 11-29: SUSPENDED. VM cases97: the product output on the 2026 Facades sample (2 partitions, type 1391442) passed every offline
# gate but Revit opened it with 107 'Some families have become unusable' warnings (control 0). Only a lab escape hatch remains.
if ren26 and os.environ.get('RVTBALLET_DUP_OWNER_TYPE_2026MP') != 'lab-unsafe': refuse('Revit 2026 file with %d element partitions: the rename-up layout is suspended (VM cases97: families became unusable on the Facades sample)' % len(R.header_partitions(a.seed)))
if ren26:
    # c3x-opusdiag 11-28: build in the HIGHEST header partition (Revit renames it up); rows map to their first-match partition, so newest-by-rows
    # (/39 on the Electrical sample) is not the stream Revit renames (/41)
    newest = max(R.header_partitions(a.seed), key=lambda p: int(p.split('/')[1]))
    sys.path.insert(0, HERE); import adiff, rvt_dit_episode as _D
    new_ep = _D.top_epb(adiff.graw(a.seed, 'Global/DocumentIncrementTable'))
    old_ep = max((t[1] for t in tr.values() if t[1] < 0xffffffff), default=None)
    if old_ep is None or new_ep != old_ep + 1: refuse('episode layout not the modelled one (DIT top %s, newest row episode %s)' % (new_ep, old_ep))
    n_old = sum(1 for t in tr.values() if t[1] == old_ep)
elif not new23 and inplace != (yr in (2024, 2026)): refuse('Revit %d file with %d element partition(s): only 2024/2026 single-partition and 2025 multi-partition layouts are VM-proven' % (yr, len(R.header_partitions(a.seed))))
if inplace and where[a.eid] != newest: refuse('type %d is not in the build partition %s' % (a.eid, newest))
ep = new_ep if ren26 else max((t[1] for i, t in tr.items() if where.get(i) == newest and t[1] < 0xffffffff), default=None)
if ep is None: refuse('episode of %s not found' % newest)
tmp = tempfile.mkdtemp(prefix='dupown_', dir=os.path.dirname(os.path.abspath(a.out)) or '.')
try:
    s1, s2 = os.path.join(tmp, 's1.rvt'), os.path.join(tmp, 's2.rvt')
    base = a.seed
    if new23:       # empty partition N+1 from rules (stub_stream, Revit 2023 stamps; equal to Revit's own empty /57 apart from deflate bytes)
        import cfb, rvt_add_newlayer as _NL
        c = cfb.CFB(open(a.seed, 'rb').read()); st = c.streams(); newp = 'Partitions/%d' % (int(newest.split('/')[1]) + 1)
        if newp in st: refuse('%s already exists' % newp)
        tmpl = next(e for e in c.entries if e.type == 2 and c.path(e).lstrip('/') == newest)
        cfb.add_stream(c, 'Partitions', newp.split('/')[1], _NL.stub_stream(bytes(st[newest].data), W=4), template=tmpl)
        base = os.path.join(tmp, 's0.rvt'); cfb.write(c, base)
        s0 = cfb.CFB(open(base, 'rb').read()).streams()
        if sorted(s0) != sorted(list(st) + [newp]) or any(bytes(s0[n].data) != bytes(st[n].data) for n in st): refuse('stub partition step changed other streams')
        newest = newp
    cmd = [sys.executable, os.path.join(WL, 'gen_cascade.py'), base, s1, '--src', str(a.eid), '--tmpl-part', where[a.eid], '--part', newest, '--name', a.name] + ([] if inplace and not new23 else ['--supersede', 'family+src+members'])
    if a.first_id: cmd += ['--first-id', str(a.first_id)]
    if not inplace and not ren26: cmd += ['--allow-no-family']      # family-less type (m_famId=-1): Revit 2025 twin changes no existing element (queue 39); 2024 untested -> refused there
    env = dict(os.environ, WL_2026_RENAME_RECIPE='1', WL_XPART_ANYYEAR='1', WL_CASCADE_ANY_PART='1') if ren26 else dict(os.environ, WL_XPART_ANYYEAR='1', WL_CASCADE_ANY_PART='1') if new23 else None
    r = _run(cmd, capture_output=True, text=True, cwd=WL, env=env)
    if r.returncode or not os.path.exists(s1): refuse('cascade builder: %s' % (r.stdout + r.stderr).strip().splitlines()[-1:])
    nofam = bool(re.search(r'^family none$', r.stdout, re.M))
    # c3x-opusdiag 11-28: the cases74 escape (2025 HVAC: untouched FamilySymbol 55629 of the edited Family lost Height/Width, every offline gate
    # passed) was caused by copying the Family without its m_famId members; Revit's twin re-saves them byte-identical. gen_cascade
    # family+src+members copies them (VM cases86 new-partition + cases88 this layout: 100 percent untouched identical); vcheck now FAILs a
    # Family copy without its members (family_members_missing), so the 2025 with-Family mode is re-enabled behind that gate.
    vargs = []
    if new23 and nofam: refuse('family-less type on Revit %d: no Revit twin yet' % yr)
    if inplace and not new23:
        # 2024 in place: the Family absorbed-set record is patched in its only copy (VM cases69b tc24n); declare exactly that id as edited
        # so vcheck still compares every OTHER seed record byte for byte (without it the gate refused the VM-proven layout)
        famm = re.search(r'^family (\d+)$', r.stdout, re.M)
        if not famm: refuse('cascade builder reported no Family')
        nidm = re.search(r'new ids \[([^\]]*)\]', r.stdout)
        if not nidm: refuse('cascade builder reported no new ids')
        # vcheck with a manifest also requires the EXACT set of new ids (any non-reserved key lists them)
        mf = os.path.join(tmp, 'manifest.json'); json.dump({'edited': [int(famm.group(1))], 'new': [[int(x)] for x in nidm.group(1).split(',')]}, open(mf, 'w')); vargs = ['--manifest', mf]
        os.replace(s1, s2)
    elif nofam:
        os.replace(s1, s2)      # no existing element edited: no superseding copy, no row change; vcheck --seed must still PASS
    else:
      fam = re.search(r'superseding copies \[(\d+)', r.stdout)
      if not fam: refuse('cascade builder reported no superseding Family copy')
      fam = int(fam.group(1))
      if ren26:      # Revit 2026 rename-up episode (VM cases94): rename newest up, re-point its episode's rows, DIT record count = records written
        sup = re.search(r'superseding copies \[([^\]]*)\]', r.stdout).group(1).split(','); nids = re.search(r'new ids \[([^\]]*)\]', r.stdout).group(1).split(',')
        s1b = os.path.join(tmp, 's1b.rvt')
        e2 = dict(os.environ, EP_RENAME_NEWEST='1', EP_BUMP_F1_FROM=str(old_ep), EP_DIT_USER='User', EP_DIT_COUNT=str(len(sup) + len(nids)))
        r1 = _run([sys.executable, os.path.join(HERE, 'rvt_new_episode.py'), a.seed, s1, s1b], capture_output=True, text=True, env=e2)
        m1 = re.search(r'OK EP=(\d+) .* changed=(\d+)', r1.stdout); m2 = re.search(r'renamed %s -> (Partitions/\d+)' % re.escape(newest), r1.stdout)
        if r1.returncode or not m1 or not m2 or not os.path.exists(s1b): refuse('new episode step failed: %s' % (r1.stdout + r1.stderr).strip().splitlines()[-1:])
        if int(m1.group(1)) != new_ep or int(m1.group(2)) != n_old: refuse('new episode step: EP %s changed %s, expected %d and %d' % (m1.group(1), m1.group(2), new_ep, n_old))
        s1, newest = s1b, m2.group(1)
      if new23:       # new save episode (2023 DIT W=4 keep=(6,13), byte-exact vs 2 Revit twins apart from time/count); the Family row moves to it
        s1b = os.path.join(tmp, 's1b.rvt')
        r1 = _run([sys.executable, os.path.join(HERE, 'rvt_new_episode.py'), a.seed, s1, s1b], capture_output=True, text=True, env=dict(os.environ, EP_DIT_USER='User'))
        m1 = re.search(r'OK EP=(\d+) rows \d+->\d+ new=(\d+) changed=(\d+)', r1.stdout)
        nnew = len(re.search(r'new ids \[([^\]]*)\]', r.stdout).group(1).split(','))
        if r1.returncode or not m1 or not os.path.exists(s1b): refuse('new episode step failed: %s' % (r1.stdout + r1.stderr).strip().splitlines()[-1:])
        if int(m1.group(1)) != ep + 1 or int(m1.group(2)) != nnew or int(m1.group(3)) != 0: refuse('new episode step: EP %s new %s changed %s, expected %d, %d, 0' % (m1.group(1), m1.group(2), m1.group(3), ep + 1, nnew))
        s1, ep = s1b, int(m1.group(1))
      r2 = _run([sys.executable, os.path.join(WL, 'exp_rowbump.py'), s1, s2, '--id', str(fam), '--ep', str(ep), '--part', newest], capture_output=True, text=True, cwd=WL)
      if r2.returncode or not os.path.exists(s2) or 'row before' not in r2.stdout: refuse('Family row update failed: %s' % (r2.stdout + r2.stderr).strip().splitlines()[-1:])
    import rvt_parents_check as _pc
    bad = _pc.check(a.seed, s2)[1]
    if bad: refuse('new element header parents invalid (%s)' % '; '.join('%d: %s' % b for b in bad[:3]))
    v = _run([sys.executable, os.path.join(WL, 'vcheck.py'), '--seed', a.seed, s2] + vargs, capture_output=True, text=True, cwd=WL)
    if 'RESULT PASS' not in v.stdout: refuse('offline validator: %s' % [l for l in v.stdout.splitlines() if l.startswith(('FAIL', 'RESULT'))][:4])
    sys.path[:0] = [os.path.expanduser('~/rvt-research')]; os.environ['RVT_GEOM'] = '1'
    import rvt_geometry as G
    if not G.file_geometry_index(s2): refuse('output does not read back')
    if _seed_fp(a.seed) != _fp0: refuse('the input file changed while the copy was being built')
    import rvt_publish as _pb
    try: _pb.publish_new(s2, a.out)      # an output created during the build is never replaced (c3x-opusdiag 11-28)
    except _pb.OutputExists: refuse('output file %s appeared while building; not overwritten' % a.out)
    nid = re.search(r'new ids (\[[^\]]*\])', r.stdout)
    fm = re.search(r'^family (\d+|none)$', r.stdout, re.M)
    print('ok', a.out, 'new ids', nid.group(1) if nid else '?', 'family', fm.group(1) if fm else '?')
finally:
    shutil.rmtree(tmp, ignore_errors=True)
