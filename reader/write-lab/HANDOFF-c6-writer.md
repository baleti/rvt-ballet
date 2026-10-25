# HANDOFF c6-writer (claude6), 2026-10-19
State: no half-done edits. write-lab is git-excluded (public $HOME repo), nothing to commit. No remote-host jobs running; jobq running (restart after reboot: systemd-run --user --unit=jobq -p Restart=always -p MemoryMax=1G --working-directory=$HOME/rvt-research/write-lab python3 -u pipeline/jobq.py).
Done: V/G reruns 2026 (filters/hide/markers) + both vg_link_target.rvt; multi-room per level (genroom.py, rooms_level, PASS 2024+2026, scenes/classtests/*roommulti1*); free-size roofs offline (roof_rects, make_roof_group, specs/roofs3_*, vcheck PASS, reader bbox exact).
Parked (remote-host VMs were down): pipeline/hold/1210,1211 (roofs3 protocol 2024/2026), 1212 (dims regression) -> move to pipeline/queue when VMs return; also redeliver roommulti1 scenes to the dev VM.
Next: pure-writer tags, general door/window wall cuts, rooms on L1, roofs D>=W / upper levels. Details: HANDOFF.md tail, LOG.md tail, WRITER.md.
