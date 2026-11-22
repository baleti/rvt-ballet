"""ADD into a multi-partition file must not target a partition that holds no element records (c1x-opusjudge 2026-11-22).
Autodesk Snowdon Towers Electrical 2026 original: ElemTable rows only in Partitions/38 and 39; the old 'last big partition' rule chose 41,
Revit 2026 opened the output and silently dropped the new wall (VM). Expect REFUSED, exit 1, no output file. Autodesk sample only; skips if absent."""
import os, sys, subprocess, tempfile
SRC = os.path.expanduser(os.environ.get('EP_SRC', '~/rvt-research/corpus/2026/56_Snowdon_Towers_Sample_Electrical.rvt'))
OP = 'aw:-250:-100:-240:-88:12:1363065:-16.916666666666664:252:21885:1592530:0.3333333333333333'
def main():
    if not os.path.exists(SRC): print('skip: no sample'); return
    d = tempfile.mkdtemp(); out = os.path.join(d, 'o.rvt')
    env = {k: v for k, v in os.environ.items() if k not in ('PART', 'RVT_ADD_EMPTYPART_OK')}; env.update(YEAR='2026', RVT_ADD26_EXPERIMENT='1')
    r = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'rvtedit.py'), SRC, out, OP], env=env, capture_output=True, text=True, timeout=3000)
    assert r.returncode != 0 and 'holds no element records' in (r.stdout + r.stderr), (r.returncode, (r.stdout + r.stderr)[-600:])
    assert not os.path.exists(out), 'output written'
    print('add empty-partition guard ok')
if __name__ == '__main__': main()
