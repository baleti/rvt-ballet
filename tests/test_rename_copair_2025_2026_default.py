"""c4x-opusyears 210: type rename co-renames its FamSymSurrogate BY DEFAULT on 2025/2026 (strict VM twin PASS j210: 2025/2026
Construction template 407/408, 2026 Snowdon Structural 378/379). Without RVTBALLET_RENAME_COPAIR the rename of 407 is accepted and the
surrogate 408 carries the new name; the 2025 Structural 378 rename (surrogate in a different partition) stays refused with the source
untouched. Autodesk samples under ~/rvt-research/corpus; skips if absent. Fails before 210 (2025/2026 not in COPAIR_YEARS: refused)."""
import os, sys, tempfile
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
C = os.path.expanduser('~/rvt-research/corpus')
T = {2025: C + '/2025/74_Construction-DefaultMetric.rte', 2026: C + '/2026/77_Construction-DefaultMetric.rte'}
S25 = C + '/2025/49_Snowdon_Towers_Sample_Structural.rvt'
if not all(os.path.exists(p) for p in list(T.values()) + [S25]): print('skip: samples absent'); sys.exit(0)
os.environ['RVT_GEOM'] = '1'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; os.environ.pop('RVTBALLET_RENAME_COPAIR', None)
sys.path[:0] = [H, os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
from rvtballet import edit
import rvt_xcache


def ren(buf, eid, val):
    return edit.apply_full(buf, [edit.validate_op({'op': 'set_string', 'eid': eid, 'field': 'SymbolInfo.m_name', 'value': val})])


# one model per process (host RAM: a single process holding the two templates and then the 27 MB Structural file exceeded 3 GB)
CASE = sys.argv[1] if len(sys.argv) > 1 else None
if CASE is None:
    import subprocess
    rcs = [subprocess.call([sys.executable, '-u', os.path.abspath(__file__), c]) for c in ('2025', '2026', 's25')]
    assert rcs == [0, 0, 0], rcs
    print('ok'); sys.exit(0)
bad = 0
for y, src in T.items():
    if CASE != str(y): continue
    buf = open(src, 'rb').read()
    v = 'c210 default %d' % y
    try:
        out = ren(buf, 407, v)[0]
        tf = tempfile.mkdtemp() + '/co.rte'; open(tf, 'wb').write(out)
        sn = [r.get('fields', {}).get('m_name') for k, r in rvt_xcache.get_x(tf)['recs'].items() if k[0] == 408 and k[1] == 'FamSymSurrogate']
        print(y, 'accepted, surrogate 408 name:', sn)
        if sn != [v]: print('FAIL surrogate not co-renamed', y); bad += 1
    except edit.EditError as e: print('FAIL', y, 'refused |', str(e)[:120]); bad += 1
    assert open(src, 'rb').read() == buf
if CASE == 's25':
    buf = open(S25, 'rb').read()
    try: ren(buf, 378, 'c210 split'); print('FAIL 2025 Structural split-partition rename accepted'); bad += 1
    except edit.EditError as e: print('2025 Structural refused |', str(e)[:120])
    assert open(S25, 'rb').read() == buf
assert bad == 0, bad
print('case', CASE, 'ok')
