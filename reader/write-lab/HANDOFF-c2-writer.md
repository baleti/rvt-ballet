# HANDOFF c2-writer (account claude2) - paused 2026-10-15 by the session budget guard (50%)
Running (remote-host transient units, leave on): jobq + deliverd. Restart if gone:
  systemd-run --user --unit=jobq -p Restart=always -p MemoryMax=1G --working-directory=$HOME/rvt-research/write-lab python3 -u pipeline/jobq.py
  systemd-run --user --unit=deliverd -p Restart=always -p MemoryMax=1G --working-directory=$HOME/rvt-research/write-lab bash -c 'while true; do nice python3 pipeline/deliver.py; sleep 120; done'
VM: remote-host ci-20261011-194452 (CID 30). No remote-host jobs of mine are running.
Queue at pause: 0161_full_{2024,2026} (full scenes with the improved L1 viewport-centre estimate), 0162_roombox1_{2024,2026} (rerun to record both API audits; earlier logs lost the audit-off line to `tail -12`, now tail -40).
All work below is tested (protocol PASS) unless marked; details in PROGRESS.md and LOG.md M28.
Done 2026-10-15: writer 5-8x faster (byte-identical), reproducible GUIDs, 2026 short-last-page bug (wledit._shrinkpad) -> 2026 small files + 2026 grids now PASS, door bbox bugs fixed + all door scenes re-PASSed, pure-writer rooms (Scene.room_box + AllPlanTopologies) PASS 2024+2026 with exact areas, CLI `rooms` key, full-coverage scenes PASS both years, deliver/regression_matrix fixed (scenes/REGRESSION.md: 48 PASS rows).
Next:
 1. Check 0161 (viewport L1 delta should be ~0.01 ft) and 0162 (API audit off/on both ok); rerun `python3 pipeline/deliver.py; python3 tools/regression_matrix.py`.
 2. Rooms on L1 / several rooms per level: needs merging topologies into one LevelRoomPlan (seed L1 plan 301588); currently finishing pass only.
 3. Remaining list from HANDOFF-c4-writer.md: free-size roofs/ceilings, wall cuts general case in pure writer, dims/tags/filled regions as pure writer output, MEP/groups/worksets, years 2021-23/25 parked.
Gotchas: never `pgrep -f`/`pkill -f` with a pattern that also appears in your own command line (killed my own shells twice); do not name scratch scripts like stdlib modules (re.py).
