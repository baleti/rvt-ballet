# HANDOFF c5-sheets -> claude3 (2026-10-17)

## Trees and state
- ~/src/rvt-sheets = DEMO tree (master), release 21 = e0dc324, tag `demo-ready`. Never edit; merge only, after the release routine (see sheets_c5_state.md memory file / HANDOFF.md).
- ~/src/rvt-sheets-dev (branch dev) is ahead of master by: tools (view_peak*.py, sched_dump.py), HANDOFF/PROGRESS, annot docs, and the **schedule layout fit** (schedule.py, NOT in the cache key so no warm needed): text em 1.2 x type size (2020 files) / size/0.72 (2022+ files, `units.is_2022_plus`), grid-schedule rows >= 1.59 x em, title row boxed, headings wrap / sit in the lower heading row, blank spacer row before data (m_showInitialSpacer). `RVT_SCHED_FIT=0` restores the old behaviour. Verified only on 2020 Residential sheet 236772 (image score 79.0 -> 79.9, row lines within 1 px; cover sheet 205200 unchanged 89.8).
- ~/src/rvt-sheets-exp (branch exp) is merged into dev. ~/src/rvt-sheets-annot (branch annot, c2/c3-annot) merged into dev up to its docs commits; merge again when annot asks (resolve PROGRESS.md by keeping both sides; never leave a merge in conflict while warm_h1.sh retries, it rsyncs dev each attempt).

## BEFORE releasing the schedule change to master
- Snowdon Cover Sheet S000 (921485) uses the 2022+ path (em = size/0.72, rows 0.023 ft): the sheet-index table now spans x 3.078..3.415 ft, y 0.803..1.119 ft (fits the sheet). NOT yet compared with Revit: asked c3-qa (~/src/rvt-qa/FROM-SHEETS.md) to re-measure text size / row pitch / drift with RVTSHEETS_DIR=~/src/rvt-sheets-dev. Check the table does not overlap other sheet content, then merge dev -> master with smoke on the 5 demo files + tools/snowdon_l2_check.py + qa-regress --dev, `git tag -f demo-ready`.
- Release routine otherwise unchanged: merge annot, snowdon_l2_check (ALL OK), qa-regress --dev, queue out/c5/warm_h1.sh on remote-host (new log name each time) only if a key file changed, smoke 5 demo files from dev (~3.4 s each = cache hit), `git merge dev` in ~/src/rvt-sheets, smoke + snowdon check again, tag, H1-QUEUE line.

## h1run jobs
- h1-sheets-vpeak3 (view_peak 2017/04_rme_basic, 12 views) may still be running; harmless, result not needed. Other h1-sheets-* units are finished/failed leftovers. No watchers or warm loops of mine are running.

## Done this session (all on master unless noted)
Releases 19-21: hatch dash guard (2017 rac_advanced "Ground floor" 6.6 GB -> 2.5 GB, the memory-kill cause), chunked hlr visible_parts, annot scope boxes / framing above cut / witness gaps / dims below range / generic-model gate, above-cut visibility rule (framing, columns, rebar, foundations, connections, floors: rst basic element precision .9607 -> .9735). Robust sweep #4: 77/78 files OK (one kill under remote-host load at the 4.5 GB cap; MEP plans peak ~3.8-4.4 GB cumulative, no single allocator).

## Open items / parity numbers
- Schedules: Revit grid lines are 1 px black in PNG (not a gap); Snowdon reading pending (above). Schedule text for gridless lists still 1.2 x (unverified on 2022+).
- rst basic 8157 North DXF P/R .659/.936; rst Cross Section 'Ref Beam system' level and '88.9x5.0CHS' tag; Rosetta section 303741 in East/West elevations (ours yes, Revit no); Commercial floor 216070 and building pads in elevations; Commercial detail callout stair/railing offset (196826).
- Parametric family curves (column height, anchor bolt length, door/window symbols) not evaluated; graphical column schedules; surface-pattern clipping in elevations; topography contours; perspective 3D; linked models.
- 2017 MEP files are near the 4.5 GB robust cap (4.4 GB peak on 04_rme_basic).
- Pitfalls: zsh does not word-split unquoted $var (use explicit commands); remote-host guard needs MemAvailable >= 11 GB (jobs retry every 2 min); qa-view needs ~/src/rvt-qa/.venv/bin/python and RVTSHEETS_DIR to pick the tree.
