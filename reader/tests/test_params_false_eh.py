"""rvt_params must not take Category / Design Option ids from a false (misaligned) ElementHeader (c7x-opusyears 2026-11-23, item 39): on Autodesk rst_basic 2023
ParamElemExternal 1372251 has a false header (false_eh True: family 4294901760, design option 37027840); its ids must read -1 like on 2022, so an unrelated delete does not
show it as changed. Needs ~6 GB (run on a big host); skipped when the sample is missing. RVT_KEEP_FALSE_EH=1 restores the old behaviour (the test then fails)."""
import os, sys, glob
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
fs = glob.glob(os.path.expanduser('~/rvt-research/corpus/2023/*rst_basic_sample_project.rvt'))
if not fs: print('SKIP no sample'); sys.exit(0)
import rvt_params
d = rvt_params.params(fs[0])[1372251]; p = d.get('params', d)
assert p.get('Category|ElementId') == -1 and p.get('Design Option|ElementId') == -1, {k: p.get(k) for k in ('Category|ElementId', 'Design Option|ElementId')}
assert p.get('Design Option|String') == 'Main Model'
print('PASS test_params_false_eh')
