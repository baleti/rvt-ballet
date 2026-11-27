"""# RVT_TEST_TIMEOUT=2400. 4-byte floor move enabled for 2021-2023 under the 2020-2023 opt-in RVTBALLET_PRE2024_OPS=1 alone (no
RVTBALLET_SKETCHMOVE_4B): VM PASS on 3 files per year (Arch_Link j33/j36, Technical school j40/j44, Revit-made API floors j52/j55).
Autodesk Technical school 2022 floor 200929 +1 ft x: accepted and byte-identical to the RVTBALLET_SKETCHMOVE_4B=1 output that passed the VM;
refused without PRE2024_OPS. Roofs keep the research flag: Commercial 2020 roof 155712 refused with PRE2024_OPS alone. Before
(c2x-opusmoves 2026-11-27) the floor was refused without RVTBALLET_SKETCHMOVE_4B. Skipped when the samples are absent."""
import os, sys
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, R)
for p in ('~/rvt-research', '~/rvt-research/write-lab'): sys.path.insert(0, os.path.expanduser(p))
T = os.path.expanduser('~/rvt-research/corpus/2022/33_Technical_school-current_m.rvt')
C = os.path.expanduser('~/rvt-research/corpus/2020/19_Commercial_Sample_Project.rvt')
if not (os.path.exists(T) and os.path.exists(C)): print('skip'); sys.exit(0)
for k in ('RVTBALLET_SKETCHMOVE_4B', 'RVTBALLET_PRE2024_OPS'): os.environ.pop(k, None)
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVT_CORE_NOCACHE='1')
from rvtballet import edit
mv = lambda e: [edit.validate_op({'op': 'move', 'eid': e, 'dx': 1.0, 'dy': 0.0, 'dz': 0.0})]
src = open(T, 'rb').read(); bad = []
def run(b, e):
    try: return edit.apply_full(b, mv(e))[0]
    except edit.EditError as x: return x
r0 = run(src, 200929)
if not isinstance(r0, edit.EditError): bad.append('accepted without PRE2024_OPS')
os.environ['RVTBALLET_PRE2024_OPS'] = '1'
r1 = run(src, 200929)
if isinstance(r1, edit.EditError): bad.append(('refused with PRE2024_OPS', str(r1)[:200]))
r2 = run(open(C, 'rb').read(), 155712)
if not isinstance(r2, edit.EditError): bad.append('2020 roof accepted without RVTBALLET_SKETCHMOVE_4B')
os.environ['RVTBALLET_SKETCHMOVE_4B'] = '1'
r3 = run(src, 200929)
if isinstance(r1, bytes) and r1 != r3: bad.append('bytes differ from the SKETCHMOVE_4B (VM PASS) output')
if bad: print('FAIL', bad); sys.exit(1)
print('OK 2022 floor 200929 move: refused without PRE2024_OPS, accepted with it (bytes == VM-PASS opt-in output); 2020 roof still needs the research flag')
