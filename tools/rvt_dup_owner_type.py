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
OFF by default: RVTBALLET_DUP_OWNER_TYPE=1 enables it; Revit 2024 and 2026 (single partition, in place) and 2025 (multi-partition) only."""
import json, os, re, subprocess, sys, tempfile, argparse, shutil
WL = os.path.expanduser('~/rvt-research/write-lab'); HERE = os.path.dirname(os.path.abspath(__file__))
def refuse(msg): sys.exit('REFUSED: %s; nothing written' % msg)
import signal as _sig      # c3x-opusdiag 11-28: a SIGTERM (timeout, service stop) skipped the finally clause and left the dupown_* build dir behind
_sig.signal(_sig.SIGTERM, lambda *_: refuse('interrupted (SIGTERM)'))
ap = argparse.ArgumentParser(); ap.add_argument('seed'); ap.add_argument('out'); ap.add_argument('eid', type=int); ap.add_argument('name')
ap.add_argument('--first-id', type=int); a = ap.parse_args()
if os.environ.get('RVTBALLET_DUP_OWNER_TYPE') != '1': refuse('owner-type duplicate is experimental (set RVTBALLET_DUP_OWNER_TYPE=1)')
if os.path.exists(a.out): refuse('output file already exists')
if os.path.realpath(a.seed) == os.path.realpath(a.out): refuse('output path equals the input file; this tool writes a copy only')
sys.path[:0] = [WL, os.path.join(HERE, '..'), HERE]
import cfb as _cfb
try: yr = int(re.search(r'(20[12]\d)', bytes(_cfb.CFB(open(a.seed, 'rb').read()).streams()['BasicFileInfo'].data).decode('utf-16le', 'ignore')).group(1))
except Exception: refuse('cannot read the Revit version of the file')
if yr not in (2024, 2025, 2026): refuse('owner-type duplicate is VM-proven on Revit 2024, 2025 and 2026 (single partition) only (this file is %d)' % yr)
from rvtballet import save as _sv, edit as _ed
_ws = _sv.worksharing_state(open(a.seed, 'rb').read())
if not (_ws or '').startswith('Not enabled'): refuse('workshared model (%r)' % (_ws,))
_ed._check_element_name(a.name)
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
if yr == 2026 and not inplace: refuse('Revit 2026 file with %d element partitions: Revit moves the newest partition on this save, not modelled (single-partition 2026 files are supported)' % len(R.header_partitions(a.seed)))
if inplace != (yr in (2024, 2026)): refuse('Revit %d file with %d element partition(s): only 2024/2026 single-partition and 2025 multi-partition layouts are VM-proven' % (yr, len(R.header_partitions(a.seed))))
if inplace and where[a.eid] != newest: refuse('type %d is not in the build partition %s' % (a.eid, newest))
ep = max((t[1] for i, t in tr.items() if where.get(i) == newest and t[1] < 0xffffffff), default=None)
if ep is None: refuse('episode of %s not found' % newest)
tmp = tempfile.mkdtemp(prefix='dupown_', dir=os.path.dirname(os.path.abspath(a.out)) or '.')
try:
    s1, s2 = os.path.join(tmp, 's1.rvt'), os.path.join(tmp, 's2.rvt')
    cmd = [sys.executable, os.path.join(WL, 'gen_cascade.py'), a.seed, s1, '--src', str(a.eid), '--tmpl-part', where[a.eid], '--part', newest, '--name', a.name] + ([] if inplace else ['--supersede', 'family+src+members'])
    if a.first_id: cmd += ['--first-id', str(a.first_id)]
    if not inplace: cmd += ['--allow-no-family']      # family-less type (m_famId=-1): Revit 2025 twin changes no existing element (queue 39); 2024 untested -> refused there
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=WL)
    if r.returncode or not os.path.exists(s1): refuse('cascade builder: %s' % (r.stdout + r.stderr).strip().splitlines()[-1:])
    nofam = bool(re.search(r'^family none$', r.stdout, re.M))
    # c3x-opusdiag 11-28: the cases74 escape (2025 HVAC: untouched FamilySymbol 55629 of the edited Family lost Height/Width, every offline gate
    # passed) was caused by copying the Family without its m_famId members; Revit's twin re-saves them byte-identical. gen_cascade
    # family+src+members copies them (VM cases86 new-partition + cases88 this layout: 100 percent untouched identical); vcheck now FAILs a
    # Family copy without its members (family_members_missing), so the 2025 with-Family mode is re-enabled behind that gate.
    vargs = []
    if inplace:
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
      r2 = subprocess.run([sys.executable, os.path.join(WL, 'exp_rowbump.py'), s1, s2, '--id', str(fam), '--ep', str(ep), '--part', newest], capture_output=True, text=True, cwd=WL)
      if r2.returncode or not os.path.exists(s2) or 'row before' not in r2.stdout: refuse('Family row update failed: %s' % (r2.stdout + r2.stderr).strip().splitlines()[-1:])
    import rvt_parents_check as _pc
    bad = _pc.check(a.seed, s2)[1]
    if bad: refuse('new element header parents invalid (%s)' % '; '.join('%d: %s' % b for b in bad[:3]))
    v = subprocess.run([sys.executable, os.path.join(WL, 'vcheck.py'), '--seed', a.seed, s2] + vargs, capture_output=True, text=True, cwd=WL)
    if 'RESULT PASS' not in v.stdout: refuse('offline validator: %s' % [l for l in v.stdout.splitlines() if l.startswith(('FAIL', 'RESULT'))][:4])
    sys.path[:0] = [os.path.expanduser('~/rvt-research')]; os.environ['RVT_GEOM'] = '1'
    import rvt_geometry as G
    if not G.file_geometry_index(s2): refuse('output does not read back')
    import rvt_publish as _pb
    try: _pb.publish_new(s2, a.out)      # an output created during the build is never replaced (c3x-opusdiag 11-28)
    except _pb.OutputExists: refuse('output file %s appeared while building; not overwritten' % a.out)
    nid = re.search(r'new ids (\[[^\]]*\])', r.stdout)
    fm = re.search(r'^family (\d+|none)$', r.stdout, re.M)
    print('ok', a.out, 'new ids', nid.group(1) if nid else '?', 'family', fm.group(1) if fm else '?')
finally:
    shutil.rmtree(tmp, ignore_errors=True)
