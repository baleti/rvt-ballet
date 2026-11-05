"""Two size-changing edits in ONE Editor must not damage the record after the second one.
Bug (2026-11-05): Partition.replace took original-coordinate offsets but located them in the already-shifted data, so the second edit landed
at the wrong place: Revit 2024 refused the saved Snowdon Structural sample (CorruptModelException) and the reader lost a record.
Autodesk sample only (Precast template, 2024); skipped when the sample is absent."""
import os, sys, glob, tempfile
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [H, os.path.join(H, 'write-lab')]
import wledit, rvt_entities
cand = glob.glob(os.path.join(H, 'corpus', '2024', '*Precast_Detailing-DefaultMetricCHS.rte')) + glob.glob(os.path.expanduser('~/rvt-samples/*Precast*2024*'))
if not cand: print('SKIP no sample'); sys.exit(0)
f = cand[0]; x = rvt_entities.extract(f, want_all=True)
names = [(k, r['fields']['m_name']) for k, r in x['recs'].items() if k[1] == 'HVACLoadSpaceTypeElem' and isinstance(r['fields'].get('m_name'), str) and r['fields']['m_name']]
bad = []
out = os.path.join(tempfile.mkdtemp(), 'two.rvt')
for (k1, o1), (k2, o2) in [(names[0], names[1]), (names[2], names[10]), (names[20], names[21])]:
    e = wledit.Editor(f)
    for (k, old), new in (((k1, o1), 'Zq1'), ((k2, o2), 'Zq2')):
        e.set_string(k[0], next(l[1] for l in e.trace(k[0], 0)[3] if l[1].endswith('.m_name') and l[4] == old), new, match=old)
    e.save(out); y = rvt_entities.extract(out, want_all=True)
    lost = [kk for kk in x['recs'] if kk not in y['recs'] and kk[0] != 0]
    if lost or y['recs'][k1]['fields']['m_name'] != 'Zq1' or y['recs'][k2]['fields']['m_name'] != 'Zq2': bad.append((k1[0], k2[0], lost))
assert not bad, bad
print('OK two edits in one partition: no record lost, both names read back')
