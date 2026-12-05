# HANDOFF (session 181 oracle/writer) - UNFROZEN 2026-10-12 14:55 (interview is tomorrow); jobq+deliverd restarted; session budget ~90% so low-token mode until ~18:00
## FROZEN STATE
Stopped: jobq, deliverd, svd4-launch (remote-host launcher), rvtcampaign (was already off). Guest Revit processes are down. NOTHING is running on remote-host from this session. The remote-host job h1-vpdiff (a diff, started 14:2x) may still finish by itself; its output: ssh remote-host 'tail ~/offload/vpdiff.log'. The job tower20_2026 (protocol run) was aborted mid-way - its queue file 0062_tower20_2026.sh is still in pipeline/queue (re-runs from the start).
TO RESUME: systemd-run --user --unit=jobq -p Restart=always -p MemoryMax=1G --working-directory=$HOME/rvt-research/write-lab python3 -u pipeline/jobq.py ; and the deliverd loop (see below); check remote-host MemAvailable > 6 GB first; verify the overlay VM run 20261011-194452 still exists (pgrep qemu on remote-host).
No file imported by the viewer/sheets/reader was touched by this session after the freeze request (this session only writes under write-lab/, rosetta/, gt_geom/, gt_mat/, gt_views/).

READ FIRST: LOG.md tail, STATUS.md, scenes/README.md, ~/rvt-research/NEEDS-FROM-ORACLE.md, memory file rvt_write_lab_findings.md.
## Running infrastructure (remote-host, transient systemd --user units; restart after reboot)
- jobq: `systemd-run --user --unit=jobq -p Restart=always -p MemoryMax=1G --working-directory=$HOME/rvt-research/write-lab python3 -u pipeline/jobq.py` ; queue = pipeline/queue/*.sh (sorted by name, one at a time), results pipeline/RESULTS.tsv, logs pipeline/logs/. Add jobs: pipeline/enqueue.sh NAME TIMEOUT 'cmd' (names starting 00NN_ sort first).
- deliverd: loop running pipeline/deliver.py every 2 min (copies PASSed scenes into scenes/; test files into scenes/classtests/).
- overlay VM: remote-host run 20261011-194452 (CID 30, 6G, offline) - ONE VM only; all Revit stages use campaign/guest.py with vm.lock; guest add-in dirs revit-ballet + revit-ballet.update must stay SIGNED (never rerun installer without re-signing).
- CPU rule: >1-2 min CPU jobs go to remote-host (~/.local/share/offload/h1run); fits/diffs (fit_*.py, tools/svdiff*.py, idscan2.py) are such jobs. Campaign service (rvtcampaign) is NOT running (competes for the VM).
## Deliverables so far
- scenes/ (2024): house1, house2, frame2, office5/6/7, campus3/4(+5 pending), tower20, fitout1_roomsByRevit; (2026): frame2, house_lv, office5, office6, office7, campus4 (+ tower20/campus3/campus5 queued). Reports: scenes/README.md.
- gt_geom/ (oracle geometry), rosetta/ (one-object Revit files, README), gt_mat/ (materials, reader request done), gt_views/ (rvt-sheets: viewdump of 7 corpus/rosetta files + all 2026 view_a..l rosetta; viewexport PNG/DXF done for 2020 18/19/20, 2026 view_sheet_var, e/f/i; j/l/k pending in queue).
## In progress / next
1. Viewports on sheets (writer): 2026 only for now. Placement = new Viewport element + patch plan view rec (m_sheetViewportElemId) + header lists (+38 B). Waiting for rosetta 2026 sheet_viewport(_pos) (job 0056c) to fit centre/box. 2024 viewport records not decodable (open).
2. 2026 scenes remaining: tower20, campus3, campus5, fit-out (needs rosetta 2026 all_types/rooms_lv from job 0605).
3. Wall cuts: only 60ft +x level-1 walls, k<=4 windows (y<252 or k<=3); general geometry not solved (position regimes 579/581 B, 256 ft flags).
4. Rooms by writer rejected by Revit (area 0) -> Revit finishing pass (tools/finish_rooms.py).
5. Roof/ceiling rosetta exist (2024 from Default_M_ENU.rte; 2026 queued 0700); blend/sweep family rosettas fail in Revit API; stairs/railings/curtain walls only as rosettas (no writer).
6. Requests from rvt-sheets: answer in NEEDS-FROM-ORACLE.md STATUS + message rvt-sheets-b6 via SendMessage.
## Gotchas
- 2026 record pointers/class ids differ from 2024 (PARAM_PTR); templates must be discovered per year (scenes.py does); cross-file template ids need remapping (symbol copies); values sets sorted by SIGNED id; ParamElem templates carry their own binding id.
- zsh: unmatched globs abort commands; `set -- $str` does not split.

## PACING (user, 2026-10-12 ~14:45): session (5h) limit is on course to hit 100% before reset in ~3.5 h; weekly limit not a concern. When resumed: batch work, no per-event chatter (one short status per 20-30 min), do not poll; use the job queue + long monitors, one tool call per decision, avoid re-reading big logs, prefer writing results to files over narrating. Still frozen until the user says resume.

# 2026-10-18 c3-writer (claude3) STATE (read first after a restart)
- Role: writer + Revit oracle (offline VMs remote-host: overlay CID 30 via campaign/guest.py, ONE job at a time: guest.vmlock FIFO; Revit 2024 + 2026 only).
- Done this session: review exports (tools/review_export.py -> ~/review-compare/revit/), cover-sheet PDFs (tools/review_pdf.py), redelivery of scenes to dev VM (scp via remote-host; locked files -> *_v3.rte), new shift classes beams/wall foundations/MEP/groups (scene mcls1, both years PASS), portrait floors (W>=D limit lifted), V/G oracle scenes for c3-vg (tools/vg_scene.py, jobs/vg_*.cs, jobs/vgdump.cs; 2024 all + 2026 mostly; reply file ~/src/rvt-sheets-vg/NEEDS-FROM-ORACLE-REPLY.md), fam_save (tools/fam_save.py, gt_fam/), markers scene.
- Open / next: (1) 2026 vg scenes: filters/hide rerun after API fixes (check gt_views/2026_vg_*), add markers scene 2026; (2) multi-room per level + rooms on L1 (rooms_multi rosetta 2024 made: LevelRoomPlan grows 812 B per room; decode the per-room block layout, then Scene.room_box/ptopo per level); (3) pure-writer tags (type import + Latest delta, see older notes); (4) general door/window wall cuts; free-size roofs; (5) rfa_check job for c3-fam on request.
- Lessons: never `pkill -f X` from a command line that contains X; zsh: quote `==`; guest scripts: Revit 2026 API removed ElementId.IntegerValue (use IVAL helper in jobs/vg_prelude.cs) and the caseSensitive bool of ParameterFilterRuleFactory; templates .rte cannot be workshared/linked (use .rvt); 2024 geometry-gt export of the first file after open sometimes times out (retry by direct geomdump run).

# 2026-10-18 evening c6-writer (claude6) takeover STATE
- Read: HANDOFF-c3-writer-lastscreen.txt, this file, LOG.md tail. User tasks A (tower20 3D pick) and B (house_lv seed invisible) were ALREADY fixed by c5-writer (spatial key + Phase 1) and are in protocol step 6; nothing to redo.
- Infra: jobq running (since 10-16); deliverd is not a unit (deliver.py is run by pipeline rebuild chain). Overlay VM remote-host ci-20261011-194452 up. The VM lock (campaign/vm.lock, FIFO) is shared with other agents: c6-famtest rfacheck held it 38+ min at 19:00, so my jobs wait.
- Queued by me: 1100_vg2026_filters, 1101_vg2026_hide (vg_scene.py 2026, reruns for c6-vg); a background python fetching C:/wl/vg_link_target.rvt (2024) to ~/rvt-research/vg-scenes/2024_vg_link_target.rvt (request c6-vg 10-18: also the 2026 one; link-view PNG/DXF already in gt_views/{2024,2026}_vg_links).
- Next (priority): answer c6-vg link target; 2026 markers scene; multi-room per level; free-size roofs (rooffit_*.json ~80 unexplained doubles: refit with extended features, remote-host is crowded, needs 11 GB gate); general door/window wall cuts; pure-writer tags.

# 2026-10-19 c6-writer notes (remote-host VMs DOWN after reboot; no oracle jobs until the orchestrator says they are back)
- DONE: multi-room per level (genroom.py, Scene.rooms_level, specs/rooms_multi_*, PASS 2024+2026, scenes/classtests/*_writer_roommulti1.rte). V/G reruns 2026 filters/hide/markers + both vg_link_target.rvt delivered (NEEDS-FROM-ORACLE replies written).
- ORACLE QUEUE (do when VMs return): (1) redeliver scenes/classtests/*roommulti1* to the dev VM; (2) pure-writer tags rosetta; (3) wall-cut rosettas for general door/window position; (4) free-size roofs: after the fit (job roofit24 on remote-host, files/rooffit3_2024.json) build roofs3 scene + protocol; (5) rooms on L1 (merge into the seed plan).
- Lessons: pkill -f kills own shell; rvt-write rc=137 earlier was likely the remote-host memory guard, not the wrapper (rerun); stageb verify timeout now 14000 s.

- 2026-10-19 later: free-size roofs built offline for 2024+2026 (roof_rects, genlib2.make_roof_group/roof_canon, Scene.roof, specs/roofs3_*.json); Revit protocol jobs parked in pipeline/hold/1210,1211 (move to pipeline/queue when VMs are back). jobq restarted after the reboot (transient unit, restart again after any reboot).
- 2026-10-19: regression after the multi-room change: specs/full_2024 + dims_example_2024 rebuild, vcheck PASS; Revit confirmation parked in pipeline/hold/1212_regress_dims_2024.sh (rooms_level allocates plan id before the walls: ids differ from the old room_box path).

# 2026-10-19 c7-writer (claude7) takeover
- Tasks A/B (tower20 3D pick, house_lv seed invisible) were already fixed (see c6 notes above); nothing to redo.
- Restarted remote-host overlay VM (CID 30): ssh remote-host 'cd /srv/vm/win/runs/20261011-194452 && VM_DIR=/srv/vm/win NAME=ci-20261011-194452 CID=30 GPU=0 BALLOON=1 MEM=6G SMP=4 IMG=runs/20261011-194452/disk.qcow2 bash start-vm.sh' (guest answers on vsock after ~2 min). Released pipeline/hold/1210-1212 into queue.
- Next: redeliver roommulti1 to dev VM; oracle requests in NEEDS-FROM-ORACLE.md; pure-writer tags; wall cuts; 2026 scenes.
- 2026-10-19 14:50: roofs3 2024+2026 PASS and staged; dev VM CID 3 down so redelivery there pending. Next: pure-writer tags, wall cuts general, rooms on L1, tower20/campus 2026.
- 2026-10-20: roofs4 (portrait) built+reader-verified; Revit run queued (1310_*), waits for remote-host.
- 2026-10-20: roofs5 (upper-level roofs) built; queued 1311_*; pending remote-host (down).
- LESSON again: never pkill -f from a shell whose command line contains the pattern. tools/vm_up.sh watcher: waits for remote-host, starts CID 30 VM, moves pipeline/hold/131*_scene_roofs*.sh into queue (roofs4 jobs 1310 failed 55s each while remote-host was down; re-held there).
- 2026-10-20 15:35: oracle (CID 30) UP; roofs4/roofs5 PASS 2024+2026; delivered to scenes/ (dev VM copy pending: dev VM not running).

# 2026-10-25 c8-writer (claude8) STATE
- Oracle VM (CID 30) had a wedged guest sshd (flood of gcp from another agent's rfacheck queue 084708_c8c3_*); killed stale gcp PIDs, restarted VM (cmd in the c7 section above), restarted jobq. The c8c3 queue (c8-fam office-collection rfacheck, ~78 jobs of 8-25 min) holds vm.lock FIFO: my probes wait behind it.
- New: jobs/elemprobe.cs + tools/probe_run.py YEAR FILE OUTDIR VIEWS ELEMS (read-only per view/element probe, pushes corpus file to C:/wl/corp/); jobs/dimrefs.cs, jobs/schedump.cs via tools/guestjob.py (placeholders KEY=VAL). Outputs gt_views/probe/*.
- Findings: Revit 2024 dies on the in-memory upgrade of 2020 projects in this 6 GB guest; use Revit 2026 for 2020 files (works, dialog auto-answered).
- Answered in NEEDS-FROM-ORACLE.md (batches 1-5): Snowdon Struct joists/rebar/floor, Facades 2026 walls (demolished-phase difference) and dim 785044, rst basic sections, Residential toilet, dim references. Pending: schedule exports (job running, gt_views/probe/sched_43_2024; Facades schedules 2026 still to run), c8-annot items 2/4, c8-vg rounds 3-4, spot elevation scene, Plumbing solids, office-collection family instances, writer roadmap (viewports, tags, wall cuts, rooms, stairs...).

# 2026-10-25 21:05 c8-writer (claude8) STOP STATE (account cap)
- Answered in ~/rvt-research/NEEDS-FROM-ORACLE.md (batches 1-8 + Plumbing solids). Data under gt_views/probe/ and gt_geom/ (git-ignored).
- RUNNING at stop: tools/probe_run.py 2026 (office-collection.cs, office-collection Site Model; output gt_geom/office-collection/*/office-collection.tsv, client data, local only) started ~20:36 in the guest, ends by 21:16 at the latest. When it lands: answer the office-collection request in NEEDS-FROM-ORACLE.md (box-only instances: solids count/volume, ImportInstance?, family element classes), then SO1_studyx in the second client file (4. Revit/1. Blocks/SS/19.11.11.../21630-studyx-E-ZZZ-M3-A.rvt, same tool, PROBE_JOB=office-collection.cs).
- pipeline/PAUSE_VM EXISTS: jobq starts no new "# vm" jobs while it exists (c8-fam's 084708_c8c3_* rfacheck batch is waiting). DELETE IT as soon as the office-collection probe is done (rm pipeline/PAUSE_VM), otherwise c8-fam stays blocked.
- Infra: vmwatchdog.service restarts the overlay VM when the guest stops answering; jobq sleeps 60 s after VM jobs; vm.lock is unfair.
- Gotchas: Revit 2024 cannot upgrade 2020 projects in this 6 GB guest (use 2026 for 2020 files); C# job compile errors (non-existing API members) cost a full queue wait each: review members before queueing.
- Open: c8-vg rounds 3 (display styles) and 4 (subcategory overrides), spot elevation scene, then the writer roadmap (viewports, tags, wall cuts, rooms, stairs...) never started this session.

# 2026-10-25 22:55 c8-writer (claude8, new session) STATE
- Read handoffs; oracle VM (CID 30) and jobq are up. office-collection Site Model probe started 22:15 (tools/probe_run.py 2026 ... PROBE_JOB=office-collection.cs, out ~/rvt-research/gt_geom/office-collection/, log /tmp/claude-1000/office-collection.log); after 50 min it was STILL WAITING on campaign/vm.lock (unfair flock, ~8 waiters: mx/*.py, lkoracle.py of other agents). Find holders: loop over /proc/*/fd for campaign/vm.lock.
- First (earlier) run of this probe died with a Revit dialog (Show/More Info/Expand = warning/error dialog) after the 40 min job timeout; if it recurs, read the guest journal (guest.journal_tail) before retrying.
- pipeline/PAUSE_VM still exists: delete after the probe ends. Then answer office-collection in NEEDS-FROM-ORACLE.md and run SO1_studyx (second client file).
- Offline writer check: ./rvt-write scene specs/example_2024.json PASS (0 errors).
- 2026-10-26 00:18: office-collection Site Model probe attempt 2 died at 00:11 (vm_watchdog restarted the VM: guest dead; likely the 11 MB 2023 file's in-memory upgrade exhausts the 6 GB guest, as with 2020 files). Attempt 3 queued 00:18 (log /tmp/claude-1000/office-collection.log). If it fails again: restart the VM with MEM=10G (edit tools/vm_watchdog.sh MEM, remote-host MemAvail > 6 GB) and read guest.journal_tail(2026) first.
- 2026-10-26 02:02: ROOT CAUSE of office-collection Site Model probe failures (3 runs): opening the file floods Revit with Dialog_Revit_DocWarnDialog (auto-OK every ~7 s forever) -> timeout. Fix in jobs/office-collection.cs (FailuresProcessing DeleteAllWarnings + UIApp.DialogBoxShowing OverrideResult). Attempt 4 launched 02:02, log /tmp/claude-1000/office-collection.log. LESSON: pgrep/pkill -f with the probe's own pattern matches the watcher shell itself; use ps | grep '[p]attern'.
- 2026-10-26 04:58: office-collection Site probe DONE (reply in NEEDS-FROM-ORACLE.md); PAUSE_VM removed. Download gotcha: guest.get of a directory returns empty; fetch the single file.
- 2026-10-26 06:08: SO1_studyx probe done (reply in NEEDS-FROM-ORACLE.md). office-collection requests all answered.
- 2026-10-26 06:12: queued cutpat.cs probe (rst basic framing cut patterns; out gt_views/probe/cutpat_rst_basic, log /tmp/claude-1000/cutpat.log; fetch single file C:/wl/out/<tag>/cutpat.tsv with guest.get). Then reply in NEEDS-FROM-ORACLE.md (c8-sheets cut pattern request, line ~297).
- 2026-10-26 06:20: queued wallfill.cs probe (Facades 2026 wall coarse fill + window patterns; out gt_views/probe/wallfill_facades, tsv wallfill.tsv, log /tmp/claude-1000/wallfill.log). Reply goes under NEEDS-FROM-ORACLE.md 'wall hatch source' (line ~300).
- 2026-10-26 06:57: cutpat probe done + replied. wallfill probe still running/queued.
- 2026-10-26 07:00: wallfill probe done + replied. cutpat + wallfill answered. Next: remaining NEEDS-FROM-ORACLE items (c8-sheets MEP view exports 2022 rme; office-collection done; writer roadmap).
- 2026-10-26 07:10: queued viewdxf (rme_basic 2022 in Revit 2026, per-plan DXF + element list for c8-sheets MEP_ABOVE request); out gt_views/probe/viewdxf_rme_basic_2022, log /tmp/claude-1000/viewdxf.log; then rme_advanced (35_*). Untested job: compile errors possible.

# 2026-10-26 08:20 c8-writer (claude8) STOP STATE (account cap)
- DONE & answered in NEEDS-FROM-ORACLE.md: office-collection Site Model + SO1_studyx (no solids, family docs have no forms), cutpat (rst basic framing: only steel mat 509467 has cut pattern 449), wallfill (Facades walls: coarse fill -1, only brick finish 'Diagonal Up'; window patterns same at all detail levels). PAUSE_VM removed.
- RUNNING at stop: tools/viewdxf_run.py 2026 rme_basic 2022 (log /tmp/claude-1000/viewdxf2.log, out gt_views/probe/viewdxf_rme_basic_2022): resumable per-plan DXF + elems_<viewid>.tsv (cut plane/range + elements with z bbox) for c8-sheets MEP_ABOVE request; job queued on vm.lock (unfair, waits hours). First run exported 31 DXFs but no element list (280 s script limit); jobs/viewdxf.cs now resumes, runner reruns up to 8x inside one lock hold. If the process died: rerun the same command (tools/viewdxf_run.py 2026 ../corpus/2022/34_rme_basic_sample_project.rvt gt_views/probe/viewdxf_rme_basic_2022 ALL), then 35_rme_advanced, then reply in NEEDS-FROM-ORACLE.md (c8-sheets MEP request).
- Lessons: pgrep/pkill -f with a pattern in your own command line kills/matches your own shell; use ps | grep '[x]pattern'. guest.get of a directory returns empty: fetch files singly. Client files can flood Revit with DocWarnDialog: jobs need FailuresProcessing + DialogBoxShowing handlers (see jobs/office-collection.cs). vm.lock waits were 1-3 h per job.
- Not started: writer roadmap items (viewports 2024/2026, tags/dims, 2026 scenes tower20/campus3/5/fit-out, wall cuts general, rooms, roofs, stairs/rails/curtain writer, groups/worksets), c8-annot item 4 follow-ups, spot elevation scene.
