# cxl-211 CLI error paths

`rvtballet/cli.py` has no explicit `raise` statements and no bare `except`.
All nine `except` clauses were reached. The tests assert the visible result
for swallowed exceptions and the type, status, and diagnostic for conversion
failures that exit through `SystemExit`.

| Function | Handler | Synthetic trigger and observed result |
| --- | --- | --- |
| `check_input` | `OSError` | A read raises `PermissionError`. The caller gets a one-line reason. |
| `best_cached` | `OSError` during source stat | An injected mtime failure returns `None`. |
| `best_cached` | `Exception` during cache inspection | Invalid JSON in the newer candidate's metadata is silently skipped. The older completed candidate is returned. |
| `hypr_env` | `OSError` | A denied runtime-directory listing leaves the Hyprland signature unset. |
| `stale_mark` | `Exception` | Invalid metadata JSON produces the same empty marker as a cache with current stamps. |
| `prepare` | `Exception` | Invalid summary JSON yields `None elements` and the command still prints `READY` for the cached model. |
| `main` | `Exception` from conversion | An injected converter `OSError` prints a diagnostic and exits 1. |
| `main` | `OSError` writing conversion error progress | Opening the report is denied or writing it runs out of space. The command still prints the conversion diagnostic and exits 1. |
| `main`, background job | `OSError` writing job error progress | The child fails and opening the report is denied. The server is still called, with no error report for the failed job. |

## Strict expected failures

| Function | Input | Expected | Actual | Severity |
| --- | --- | --- | --- | --- |
| `main`, direct conversion | Converter raises `OSError` and the diagnostic write fails after writing a JSON fragment | Exit 1, preserve the input, and leave no incomplete progress file | Exit 1 and preserve the input, but leave truncated `progress.json` | 1 |
| `main`, background job | Child leaves a partial mesh and exits 1. Writing error progress is denied | Preserve the input and leave no partial mesh | Preserve the input but leave the mesh in the building directory without an error report | 1 |
| `ensure` | Converter writes part of a mesh, then raises `OSError` or `KeyboardInterrupt` | Propagate the exception and remove the temporary output | Propagate the exception and leave the temporary mesh | 1 |
| `ensure` | Forced rebuild with an existing completed cache and a denied final rename | Propagate the exception and retain the completed cache | Delete the completed cache before the rename and leave the replacement in the temporary directory | 2, loss of rebuildable cache |
| `best_cached` | Same-path, same-size replacement with a different mtime and a cache summary missing its mtime | Reject the cache because the source identity cannot be verified | Return the cache for the previous source without a diagnostic | 1 |

The silent metadata handlers in `best_cached`, `stale_mark`, and `prepare`
can conceal corruption of derived files. `best_cached` bypasses the corrupt
entry. `stale_mark` suppresses the stale-state indicator, and `prepare`
reports readiness with an unreadable summary. The progress handlers can
conceal damage to the status file or leave partial conversion output, as
shown above. The Hyprland fallback affects browser placement. The source
stat fallback can hide an access error while declining to use the cache.
The `shutil.rmtree(..., ignore_errors=True)` calls in `ensure` and
`main` also suppress cleanup errors, so a failed removal may leave old or
partial output on disk.

The source checkout omits the reader, platform, build, and server modules.
Tests supply local stand-ins and execute the CLI handlers without external
processes, real Revit containers, or a server. Filesystem checks cover
file bytes, modification times, and new entries under the test directory.
