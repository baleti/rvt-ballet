"""c4x-opusyears 202: renaming a type that has a partition surrogate (SysMullionFamSym 378 -> FamSymSurrogate 379, Structural 2024 pair
c1xmatas) must be refused: Revit renames both records (strict twin c202_MR/RM FAIL, 379 stale in our output). Also refused: renaming the
surrogate itself, and any rename on the wledit backend (where none of the rename checks run). A FamilySymbol with no surrogate and no
mirroring record stays renamable. Needs ~/c2x-diff/c1xmatas/base.rvt; skips if absent."""
import os, sys
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B = os.path.expanduser('~/c2x-diff/c1xmatas/base.rvt')
if not os.path.exists(B): print('skip: pair absent'); sys.exit(0)
os.environ['RVT_GEOM'] = '1'
sys.path[:0] = [H, os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
from rvtballet import edit
import rvt_xcache
buf = open(B, 'rb').read()
# one phase per process (host RAM: refusals + 20-candidate control + co-rename in one process exceeded the 3 GB cap)
PH = sys.argv[1] if len(sys.argv) > 1 else None
if PH is None:
    import subprocess
    rcs = [subprocess.call([sys.executable, '-u', os.path.abspath(__file__), p]) for p in ('refuse', 'control', 'copair')]
    assert rcs == [0, 0, 0], rcs
    print('ok'); sys.exit(0)


def ren(eid, backend='rvtedit', val='c202 test name'):
    os.environ['RVTBALLET_EDIT_BACKEND'] = backend
    return edit.apply_full(buf, [edit.validate_op({'op': 'set_string', 'eid': eid, 'field': 'SymbolInfo.m_name', 'value': val})])


bad = 0
if PH == 'refuse':
  os.environ['RVTBALLET_RENAME_COPAIR'] = '0'      # co-rename off: the stale-surrogate rename must be refused
  for lab, eid, be in (('type with surrogate', 378, 'rvtedit'), ('surrogate itself', 379, 'rvtedit'), ('wledit backend', 378, 'wledit')):
      try: ren(eid, be); print('FAIL accepted:', lab); bad += 1
      except edit.EditError as e: print('refused', lab, '|', str(e)[:90])
  assert open(B, 'rb').read() == buf

# control: a FamilySymbol with no surrogate and nothing mirroring it is still renamable
if PH == 'control':
  recs = rvt_xcache.get_x(B)['recs']
  mirrored = {str(v.get('fields', {}).get('m_elemId')) for k, v in recs.items() if k[1] in ('FamSymSurrogate', 'FamilySurrogate')}
  cand = [k[0] for k, v in recs.items() if k[1] == 'FamilySymbol' and str(v.get('fields', {}).get('m_partitionSurrogateId', 'None')) in edit._NONE_EIDS
          and 'EID(%d)' % k[0] not in mirrored]
  ok = None
  for eid in sorted(cand)[:20]:
      try: ren(eid, val='c202 ctl %d' % eid); ok = eid; break
      except edit.EditError as e:
          if 'surrogate' in str(e) or 'mirrors' in str(e): print('FAIL over-refused', eid, str(e)[:90]); bad += 1; break
  print('control renamable:', ok, '(of %d candidates)' % len(cand))
  assert ok is not None or not cand, 'no plain FamilySymbol renamable'

# co-rename (209, default on for VM-proven 2020-2026 since j208/j210): 378 is accepted and its FamSymSurrogate 379 gets the same name
if PH == 'copair':
  os.environ.pop('RVTBALLET_RENAME_COPAIR', None)
  assert edit._src_year(B) == 2024 and all(y in edit.COPAIR_YEARS for y in range(2020, 2027))
  try:
      out = ren(378, val='c209 co name')[0]
      import tempfile; tf = tempfile.mkdtemp() + '/co.rvt'; open(tf, 'wb').write(out)
      r2 = rvt_xcache.get_x(tf)['recs']
      sn = [v.get('fields', {}).get('m_name') for k, v in r2.items() if k == (379, 'FamSymSurrogate') or (k[0] == 379 and k[1] == 'FamSymSurrogate')]
      print('copair surrogate name:', sn)
      if sn != ['c209 co name']: print('FAIL copair surrogate not renamed'); bad += 1
  except edit.EditError as e: print('FAIL copair refused |', str(e)[:90]); bad += 1
  finally: os.environ.pop('RVTBALLET_RENAME_COPAIR', None)
  assert open(B, 'rb').read() == buf
assert bad == 0, bad
print('phase', PH, 'ok')
