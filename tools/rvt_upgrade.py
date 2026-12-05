#!/usr/bin/env python3
"""rvt_upgrade.py SRC.rvt TARGET_YEAR_REF.rvt DEFAULTS.pkl OUT.rvt: LAB, 'Save As newer Revit year' by schema translation (c3x-opusupgrade 2026-11-28).
VM status (2026-12-05): the rewriter alone (no translation, every Partitions member and 6 Global streams re-stored) opens in Revit 2022-2026
(full readback 2022/2023/2024/2026, screen 2025 and a vendor-original 2022 template). The translation itself FAILS: rst_basic 2022->2023 is
CorruptModel in Revit 2023, because Revit's upgrade is semantic (rst: 777 ids deleted, 564 new, AnalyticalModel* regenerated), which a schema
translator does not reproduce. Keep refused.
REFUSES unless RVT_UPGRADE_LAB=1, and always refuses (exit 3) on any object that does not round-trip, any field without a rule/default, any stream it does not handle.
See tools/rvt_upgrade_lab/ and ~/demo-state/UPGRADE-EXPERIMENT.md."""
import os, sys, runpy
if os.environ.get('RVT_UPGRADE_LAB') != '1': sys.exit('REFUSED: lab tool, output not VM-verified (set RVT_UPGRADE_LAB=1 for experiments)')
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'rvt_upgrade_lab'))
sys.argv = ['upbuild.py'] + sys.argv[1:]; runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'rvt_upgrade_lab', 'upbuild.py'), run_name='__main__')
