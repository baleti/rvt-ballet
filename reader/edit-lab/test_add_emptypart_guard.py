"""ADD into a multi-partition file must not target a partition that holds no element records (c1x-opusjudge 2026-11-22).
Autodesk Snowdon Towers Electrical 2026 original: ElemTable rows only in Partitions/38 and 39; the old 'last big partition' rule chose 41,
Revit 2026 opened the output and silently dropped the new wall (VM). Now: default target = the like-wall's partition 39 (Revit 2026 judge1 p39 PASS); RVT_ADD_EMPTYPART_REFUSE=1 keeps the refusal. Autodesk sample only; skips if absent."""
import os, sys, subprocess, tempfile
SRC = os.path.expanduser(os.environ.get('EP_SRC', '~/rvt-research/corpus/2026/56_Snowdon_Towers_Sample_Electrical.rvt'))
OP = 'aw:-250:-100:-240:-88:12:1363065:-16.916666666666664:252:21885:1592530:0.3333333333333333'
def main():
    if not os.path.exists(SRC): print('skip: no sample'); return
    me = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'rvtedit.py')
    base = {k: v for k, v in os.environ.items() if k not in ('PART', 'RVT_ADD_EMPTYPART_OK', 'RVT_ADD_EMPTYPART_REFUSE')}; base.update(YEAR='2026', RVT_ADD26_EXPERIMENT='1')
    d = tempfile.mkdtemp(); out = os.path.join(d, 'o.rvt')      # c3x-opusjudge 2026-11-22: default = the like-wall's partition 39 (Revit 2026 judge1 p39 PASS), not a refusal
    r = subprocess.run([sys.executable, me, SRC, out, OP], env=base, capture_output=True, text=True, timeout=3000); t = r.stdout + r.stderr
    assert r.returncode == 0 and 'using Partitions/39 (like-element 1592530 partition)' in t and os.path.exists(out), (r.returncode, t[-600:])
    os.remove(out); env = dict(base, RVT_ADD_EMPTYPART_REFUSE='1')      # opt-in: the old refusal
    r = subprocess.run([sys.executable, me, SRC, out, OP], env=env, capture_output=True, text=True, timeout=3000); t = r.stdout + r.stderr
    assert r.returncode != 0 and 'holds no element records' in t and not os.path.exists(out), (r.returncode, t[-600:])
    print('add empty-partition target ok (default like-element partition, opt-in refusal)')
if __name__ == '__main__': main()
