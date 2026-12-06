# cxl-280 infocli sequence findings

- **Severity 1. Stale cache after replacement.** `cache_file` and
  `_scan_cached` see a file replaced at the same path with different bytes
  and the same size and modification time. Expected a new scan. The cache
  key stays the same and the previous file's results are returned silently.
  Covered by `test_cache_rejects_same_stamp_replacement`.
- **Severity 2. Incomplete cache prevents a diff.** `_scan_cached` accepts
  a valid JSON entry whose companion NPZ file has been deleted. Expected a
  rescan to rebuild the pair. The JSON is returned and the subsequent
  `_elements` call raises `FileNotFoundError`. A refresh rebuilds both files.
  Covered by `test_cache_rebuilds_incomplete_entry`.
- **Severity 2. Memory cap persists between commands.** With
  `RVT_INFO_MEM_GB` initially unset, calling `main` with `check` and then
  `info` should launch with caps of 3.5 GB and 0.9 GB respectively. Both
  launches use 3.5 GB because `_main` stores the check default in the parent
  environment. An explicit override works for both calls.
  Covered by `test_heavy_command_cap_is_call_local`.
- **Severity 2. Stamp files rely on implicit closure.** `cache_file` opens
  three files to hash the reader code. Expected all three handles to be
  explicitly closed when the call returns. They stay open when references
  are retained, so descriptor lifetime depends on object finalization.
  The Linux descriptor sequence showed no net growth during ordinary calls
  on CPython.
  Covered by `test_cache_file_closes_stamp_handles`.

The tests use seeded synthetic byte payloads and temporary caches. The scan,
save-gate adapter, and capped child process are substituted at their call
boundaries because this checkout lacks the production reader and platform
modules. JSON and NPZ cache serialization use the real implementation.
