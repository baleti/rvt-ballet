# rvt-sheets handoff (2026-10-12 14:30, paused for the user's interview; resume only when told)
Last good commit: see `git log -1` (persistent caching, smoke-tested). Demo: `./rvt-sheets serve FILE.rvt --port 8810` -> http://127.0.0.1:8810/sheets/#local
State and numbers: PROGRESS.md (fidelity tables), COVERAGE.md (per-feature), README.md (commands), HOOKS.md (viewer integration).

## Open requests
- From the user (caching message): `./rvt-sheets warm FILE...` (parallel pre-render <=4 workers, memory-capped, progress line, remote-host via h1run for
  big files, pull cache back), READY.json + demo summary, in-page 'cached' badge + background prefetch of neighbouring sheets, timing table
  (first render vs cached) for 2020 Residential, 2024 Snowdon Structural, 2026 template. Cache layer (rvtsheets/cache.py: Cache, mark_ready)
  is in place and used by the server; warm.py not written.
- From session 187 (HOOKS.md bottom): `warm` command with final line `warmed N sheets, M views`; `GET /sheets/api/{mid}/cache.json`.
- Running on remote-host: robustness sweep `h1-robust` (tools/robust_all.sh -> ~/src/rvt-sheets/out/robust.jsonl on remote-host; pull with
  `~/.local/share/offload/h1run pull src/rvt-sheets/out/robust.jsonl`), then write the robustness table into PROGRESS.md.
- Fidelity batches still to run (remote-host): 2020 Commercial/Residential full (tools/fid_images.py), 2026 rosetta f/i/sheet/l/k exports exist.

## Known gaps (biggest first, from Revit's exports)
area/path reinforcement bars drawn bar by bar by Revit (rst sample), wall-reinforcement in sections; graphical column schedules;
3D view DXF frame (metrics only); dimension alternate units; tag label visibility; surface fill patterns; perspective 3D; section/callout
markers; spot elevations; revision clouds; linked models.
