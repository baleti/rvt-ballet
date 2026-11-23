"""Every tool in tools/ that commits a model (g.commit / atomic_commit) refuses OUT == input (realpath / samefile guard,
or atomic_commit with the base passed, which refuses it). Static check; no model files (c3x-opusjudge 2026-11-23:
write-lab gen_fill committed over its input in place)."""
import os, re

T = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools')


def test_committing_tools_guard_in_place():
    bad = []
    for f in sorted(os.listdir(T)):
        if not f.endswith('.py') or f in ('rvt_layout_guard.py', 'synth.py'): continue      # synth.py writes synthetic files from scratch (no input model)
        s = open(os.path.join(T, f), errors='replace').read()
        if not re.search(r'\.commit\(|atomic_commit\(', s): continue
        if re.search(r'realpath|samefile', s) or re.search(r'atomic_commit\([^)]*,[^)]*,[^)]+\)', s): continue
        bad.append(f)
    assert not bad, bad
