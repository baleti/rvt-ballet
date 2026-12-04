#!/usr/bin/env python3
"""rvt_group_scan.py FILE.rvt [N] [CLASS]: READ-ONLY (works on a private temp copy, nothing saved): for up to N elements of CLASS (default FamilyInstance) report which are group members
(GroupMembership.m_groupId names a real group) and how many stored string parameters (ParamValueAString.m_value records) each has. Lists grouped elements WITH a stored string
(candidates for the Save As group-guard question, item 103/106). Aggregate and ids only; Autodesk samples. env OFFSET skips the first ids."""
import os, sys, shutil, tempfile
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import rvtballet.edit as E
sys.path.insert(0, E.WL); sys.path.insert(0, E.EL); sys.path.insert(0, os.path.expanduser('~/rvt-research'))
import rvt_geometry as G, rvtedit
F = sys.argv[1]; N = int(sys.argv[2]) if len(sys.argv) > 2 else 200; CLS = sys.argv[3] if len(sys.argv) > 3 else 'FamilyInstance'; OFF = int(os.environ.get('OFFSET', 0))
d = tempfile.mkdtemp(); a = d + '/in.rvt'; shutil.copy(F, a)
ix = G.file_geometry_index(a); ids = [e for e, v in ix.items() if str(v) == CLS][OFF:OFF + N]
ed = rvtedit.Edit(a); grouped = []; withstr = []
for e in ids:
    try:
        g = E._field64(ed, e, 'GroupMembership.m_groupId')
        if g is None or E._noid(g): continue
        log = ed.g.e.trace(e)[3]; n = sum(1 for l in log if l[1] == 'ParamValueAString.m_value')
        grouped.append(e)
        if n: withstr.append((e, n))
    except Exception: continue
print('class %s: %d of %d scanned ids are group members; %d of those have a stored string parameter' % (CLS, len(grouped), len(ids), len(withstr)))
print('grouped with stored string (id, n):', withstr[:20])
shutil.rmtree(d, ignore_errors=True)
