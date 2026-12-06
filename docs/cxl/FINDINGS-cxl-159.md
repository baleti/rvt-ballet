# CLI mutation findings

The tests detected 25 targeted mutants. Each behavioral assertion passed on a
pristine copy of `rvtballet/cli.py` and failed on a copy with one source
replacement. Each replacement was checked for a unique match. Import and
compilation failures were outside the assertion used to detect a mutant.
The tests use in-memory input and cache metadata, with the CLI source copies
written under pytest's temporary directory.

| Function | Condition or boundary | Detected change |
| --- | --- | --- |
| `best_cached` | Cache name starts with the source basename and dash | Remove prefix check |
| `best_cached` | Cache name lacks the `.tmp` suffix | Remove suffix check |
| `best_cached` | Source path matches | Remove path comparison |
| `best_cached` | Source size matches | Remove size comparison |
| `best_cached` | Timestamp tolerance includes exactly 0.001 seconds | Change `>` to `>=` |
| `best_cached` | Timestamp difference just outside tolerance is rejected | Widen tolerance to 0.002 seconds |
| `best_cached` | Model phase is `done` | Invert phase comparison |
| `best_cached` | Newest build wins | Reverse build ordering |
| `best_cached` | Equal build times keep the first candidate | Replace the winner on ties |
| `best_cached` | Malformed metadata skips only its own candidate | Return immediately on malformed metadata |
| `best_cached` | Missing timestamp bypasses validation | Remove timestamp presence check |
| `best_cached` | Source stat failure returns `None` | Return the source path |
| `friendly_error` | gzip diagnostic | Remove gzip check |
| `friendly_error` | zlib diagnostic | Remove zlib check |
| `friendly_error` | Incorrect-header diagnostic | Remove header check |
| `friendly_error` | Truncation matching ignores case | Remove lowercasing |
| `friendly_error` | NotOleFile diagnostic | Invert token check |
| `friendly_error` | MemoryError diagnostic | Invert type check |
| `friendly_error` | Corruption diagnostic includes up to 120 characters of exception text | Shorten to 119 |
| `friendly_error` | Fallback includes up to 200 characters of exception text | Shorten to 199 |
| `main` | An input exactly at the size limit can proceed | Change `>` to `>=` |
| `main` | An input one byte over the size limit is rejected | Increase limit by one byte |
| `main` | `--force` bypasses the size guard | Invert the flag check |
| `main` | All inputs oversized causes exit 3 | Replace equality with greater-than |
| `check_input` | Probe reads the full eight-byte signature | Read seven bytes |

## Surviving mutation

Changing the final `best_cached` guard from `if best` to
`if best is not None` is equivalent. Both copies returned the same results
with empty and populated caches. The variable can only be `None` or a
two-item tuple, which is always truthy. These checks cover the mutations
listed above. Browser placement, process execution, and serving paths
were outside the selected mutation set.

## Bug reproduced

**Severity 1.** In `best_cached`, a cache summary with matching path and
size, a completed phase, a newer build time, and a NaN timestamp should
be skipped so the valid older entry is returned. The newer invalid entry
wins because the absolute difference is NaN and its comparison to the
tolerance is false. The function silently returns a cache directory
whose timestamp cannot match the source. The regression test is marked
strict xfail.

The `best_cached` docstring describes matching timestamps. Missing
timestamps are accepted in practice, and the test documents that behavior
with a `# NOTE:` comment.
