#!/usr/bin/env python3
"""rvt_upgrade.py SRC.rvt TARGET_YEAR_REF.rvt DEFAULTS.pkl OUT.rvt: LAB, 'Save As newer Revit year' by schema translation (c3x-opusupgrade 2026-11-28).
UNVERIFIED: no VM verdict yet (first output up1 2022->2023 rst_basic was queued on Revit 2023 judge1 when the session stopped).
REFUSES unless RVT_UPGRADE_LAB=1, and always refuses (exit 3) on any object that does not round-trip, any field without a rule/default, any stream it does not handle.
See tools/rvt_upgrade_lab/ and ~/demo-state/UPGRADE-EXPERIMENT.md."""
import os, sys, runpy
if os.environ.get('RVT_UPGRADE_LAB') != '1': sys.exit('REFUSED: lab tool, output not VM-verified (set RVT_UPGRADE_LAB=1 for experiments)')
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'rvt_upgrade_lab'))
sys.argv = ['upbuild.py'] + sys.argv[1:]; runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'rvt_upgrade_lab', 'upbuild.py'), run_name='__main__')
