# infocli docstring and comment audit

The tests use in-memory synthetic model data and decoded records. Cache tests write only temporary cache artifacts. The source-only checkout omits the platform launcher, reader infrastructure, native decoder, and save-gate integration used by these code paths. The suite exercises the Python call boundaries with stand-ins and uses NumPy for the array and NPZ checks when available.

## False, stale, or qualified claims

| Function or scope | Claim | Observed behavior |
| --- | --- | --- |
| Module docstring, plain `info` | It never touches partitions. | The metadata branch calls `rvtfile.file_info` and skips the model scan. The public stability guard can still read raw partition bytes. The small synthetic input is read in full twice by the real fingerprint path. `--snapshot` can also copy the whole source. |
| Module docstring, diff and counts | They decode full records only for requested IDs. | Ordinary header diff has no explicit full-record extraction in `infocli`, but `scan` itself requests full decoding for some metadata tags. `--deep` passes `only_ids`. `--all-records` and `counts --by` pass `want_all=True` with no ID restriction. Ops combines an unrestricted pass and a targeted pass. |
| `cache_file` | A reader change must never reuse an older result. | Source-byte changes in `fastquery`, `rvtfile`, or `categories`, and changes to `VERSION`, invalidate the key. Source outside that list, including the native decoder and `infocli` itself, has no automatic invalidation. The source digest is truncated to eight hex characters, so it cannot guarantee unique versions. |
| `_capped` docstring | Returns False in the child. | It returns `None` for both `RVT_CAPPED` and `RVT_NO_CAP`. When it starts a child it waits and returns the child's status. |
| `_capped` worker-pool comment | The worker pool uses the same cap. | The child inherits the process cap as its default query budget. An explicit `RVT_Q_MEM_GB` survives unchanged even when it differs from the process cap. |
| `_diff` | Exit 0 only when all differences are allowed or there are no differences. | Category-count-only and `--deep` field-only differences can be printed with exit 0. Header and level-name differences are checked against the allowlist. Sheet or view list inequalities each add one unexpected result regardless of IDs. The exit rule also has usage-error cases, such as `--ops` without `--all-records` (2). |
| `_deep` | Every ID maps to a record with `class`, `changed`, `only_a`, and `only_b`. | String IDs map to `class`, `fields_changed`, and the first 40 lexically sorted changed paths, or to `present` flags when one or both records are absent. A missing field in a paired record is shown as JSON null. Leaf representations and traversal have caps. |
| `_allrec` | Every record is compared field by field, with the first 20 changes reported. | One-sided counts use `(id, class)` keys, and `records` is the left-side count. Common keys first compare whole-field representations and then flatten them subject to limits. The first 20 are sorted by path. Distinct record classes sharing one changed element ID can overwrite each other in the result. |
| `_by` and its ID comment | Counts by associated level or created phase, with -1 meaning none. Implausible IDs are bad decodes and never references. | Missing fields also map to `none`. Unknown IDs outside signed int32 are grouped as `implausible`, while known IDs outside that range retain their names. The classifier tests range and name membership. These tests cannot establish whether an outlier was really a bad decode. |
| `_ops` | Every request must appear with matching old/new values. Changes beyond the 20 shown per record are unmatchable and reported as truncated. | Missing paths and wrong values are flagged, but `matched` counts present requested paths even when their values differ. Matching uses numeric tolerance and string normalization; repeated requests for the same path collapse to the last request. Truncation compares `fields_changed` with the number supplied. A refined `_deep` result can therefore match up to 40 paths. |
| `main` | Unreadable or damaged input gets one line and exit 1. | Exceptions in the usual damage path map to exit 1. Early validation failures return 2, a changed-file error returns 75, and `RVT_INFO_TRACE` re-raises general read exceptions. The message interpolates the friendly error text without removing embedded newlines. |
| `_check` | Files at most `RVT_CHECK_MB` are read and exit 0 or 1. | `_main` enforces the inclusive decimal-MB limit before dispatch. `_check` reads the whole buffer without checking size itself. It returns 2 when the save gate cannot be imported. Text shows at most 30 findings; JSON retains the full list and reports seconds rounded to one decimal. |
| `_main` argument help | `--all-records` needs about 3 GB. `--ops` passes only for the exact requested diff. | The default requested cap for heavy commands is 3.5 GB unless already configured. Peak resident memory was not measured. Ops mode can ignore one-sided full records and accept values it considers equivalent. Plain `elements` receives `--tsv` and `--limit` unchanged through the query router. |

## Claims beyond the synthetic boundary

| Function or scope | Claim | What the tests establish |
| --- | --- | --- |
| Module docstring | Metadata takes about one second. | The metadata branch and its output are covered. Elapsed time for a real model depends on the file, runtime, and stability guard. |
| Module docstring | Old callers keep working and the commands run without conversion. | Current query names and argument forwarding, metadata-only dispatch, and the local read-only command paths are covered. Historical callers and installed native backends are outside the checkout. |
| `_capped` | The child is constrained by systemd-run, a Windows Job Object, or RLIMIT_AS. | The launcher receives the memory budget, child environment, and command. Actual enforcement and worker memory use depend on the installed platform implementation. |
| `_diff`, ops refinement comment | Decoding only requested IDs recovers fields the unrestricted pass can miss behind shared pointer objects. | Targeted results replace the corresponding full-pass entries. Missing targeted entries remove stale full-pass entries. The native shared-pointer behavior cannot be reproduced with the Python stand-in. |
| `_diff` | The comparison is no substitute for opening the file in Revit. | The Python checks are exercised. Equivalence to Revit's validation is outside the suite. |
| `_check` | The save gate checks page ECC, gzip CRC and size, inflation, and container traversal, and answers whether editing is safe. | A single adapter call receives the exact whole input buffer and its findings determine the status. The detector implementation and editing safety cannot be verified here. |

## Reproduced defects

Each row has a strict expected-failure test. Severity 1 denotes silently incorrect output or success. Severity 2 denotes a recoverable failure or diagnostic defect.

| Function | Synthetic input | Expected versus actual | Severity |
| --- | --- | --- | --- |
| `cache_file` | Same name, size, and mtime with a different inode. | A replacement should receive a new key. The previous key is reused and can silently return old data. | 1 |
| `_scan_cached` / `_elements` | Readable cached JSON with its NPZ sidecar missing. | Rescan and restore the pair. JSON is accepted as a hit and the later array open fails. | 2 |
| `_main` | `counts synthetic.rvt --by=phase`. | Use local full-record grouping, just as for `--by phase`. The literal-token routing sends it to plain query, whose parser has no `--by`. | 2 |
| `_diff` | Equal headers, sheets, views and levels with different category counts. | The documented unexpected difference should fail. It is shown in the report with exit 0. | 1 |
| `_diff` / `_ops` | One requested field edit plus a record lost from the full extraction and absent from both header sets. | Exact ops verification should fail. `only_a` is reported but ignored in ops mode and exit is 0. | 1 |
| `_ops` | Two requests for one ID/path, with new values 1 and 2, where the record ends at 2. | Reject or report the unsatisfied request. The last request overwrites the first and the diff passes. | 1 |
| `_same` | Integer `2**53` and a string representing `2**53 + 1`. | Distinct IDs should fail an exact value check. Float conversion and tolerance accept them as equal. | 1 |
| `_deep` / `_allrec` | Two long values that differ beyond character 12,000 of their representation. | Report the changed path. Both omit it. The full comparison can show a differing record with zero changed fields. | 1 |
| `_allrec` | Equal field dictionaries with reversed insertion order. | Report no difference. The full representation triggers a differing record with zero changed fields, which can fail an otherwise equal full diff. | 1 |
| `_allrec` | Two changed `(id, class)` pairs with the same ID. | Preserve both changed records. One overwrites the other under the string ID. | 1 |
| `main` | Read error containing an embedded newline. | Emit a one-line message. The real friendly formatter passes the newline through and the diagnostic spans two lines. | 2 |

## Coverage added

Existing tests directly invoked only the public `infocli.main`, in `test_q10_cli_errors.py`. They covered CLI validation, errors, flags and JSON output, with some indirect `_main` execution. The new suite covers the following functions that previously had no direct test.

- `cache_file`, `_scan_cached`, and `_elements` exercise cache identity, hits, refresh, invalid JSON, and arrays readback.
- `_fmt_ft`, `_capped`, `_main`, and `_check` exercise units, launch and skip behavior, dispatch and size bounds, and integrity results. The suite reaches `_main` through `main` with a controlled stability runner.
- `_diff`, `_walk`, `_deep`, `_allrec`, `_by`, `_same`, and `_ops` exercise header and field comparisons, flattening and listing limits, count buckets, and op matching. The nested `_diff._emit` is reached through `_diff`.

The specified pytest command completed with 84 passed and 12 expected failures.
