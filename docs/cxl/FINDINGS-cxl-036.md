# cxl-036 infocli type and value robustness

Severity 1 covers silent wrong results and malformed data accepted during
validation. Severity 2 covers failures that surface as exceptions.

| Severity | Function and input | Expected | Observed |
| --- | --- | --- | --- |
| 1 | `_ops`, two requests for the same ID and path with conflicting new values | Reject the conflict or report the unsatisfied request | The later entry overwrites the earlier one. A diff matching the later entry passes with one request counted. |
| 1 | `_ops` / `_same`, requested text `"None"` and a decoded null | Report a value mismatch | String conversion makes the values equal and the edit passes. |
| 1 | `_ops`, request ID `7.75` and an actual change on ID `7` | Reject a fractional element ID | `int()` truncates the ID and the change on the wrong element passes. |
| 1 | `_ops`, empty string, empty bytes, or empty mapping as the operations list | Reject the malformed operations container | Each is treated as zero requested edits with no failure reported on an empty diff. |
| 1 | `_walk`, a literal key `"a.b"` alongside nested keys `"a"` and `"b"` | Preserve both leaves or reject the ambiguous path | Both become `.a.b` and the latter leaf silently overwrites the former. This can hide a field change in a record diff. |
| 1 | `_walk`, a NaN leaf limit | Reject the invalid bound or enforce a defined bound | Every limit comparison is false and all leaves are emitted. |
| 1 | `_scan_cached`, JSON cache containing null, an empty array or object, a negative number, NaN, or a long Unicode string | Discard the invalid summary and rebuild from the scan | Returns the malformed cached value directly and never invokes the scanner. Unparseable JSON does trigger a rebuild. |
| 1 | `cache_file`, text and encoded bytes for the same existing Unicode path | Produce the same cache filename for both representations | Hashes the bytes representation separately and returns a different cache filename. |
| 2 | `main`, scalar `None`, an integer, or NaN, or a nonempty bytes object as argv | Return a diagnostic status or exit with an argument error | Error reporting raises `TypeError` from `len(argv)` or `basename(argv[1])`. |
| 2 | `main`, a non-path object as the second argument inside argv | Return a diagnostic status or exit with an argument error | Error reporting raises a second `TypeError` from `basename`. |
| 2 | `cache_file`, `None`, a list, a dict, NaN, or an integer wider than a file descriptor | Reject the invalid path cleanly | `stat` leaks `TypeError` or `OverflowError`. Missing and overlong filenames raise the expected `OSError` subclasses. |
| 2 | `_fmt_ft`, text, bytes, containers, or an integer beyond float range | Reject the value cleanly or render it | Arithmetic leaks `TypeError` or `OverflowError`. |
| 2 | `_walk`, text, bytes, containers, or `None` as the leaf limit | Reject the invalid bound cleanly | Comparing the bound against the output length leaks `TypeError`. |
| 2 | `_same`, a huge integer | Compare without losing precision or reject the value cleanly | The float conversion leaks `OverflowError`. |
| 2 | `_ops`, nonempty text or bytes as the operations list, a scalar operations list, or a container or null ID in an operation | Reject the malformed operations cleanly | Iteration, subscripting, or integer conversion leaks `TypeError`. |

The suite runs both public functions and the pure helpers `_fmt_ft`, `_walk`,
`_same`, and `_ops`. It also exercises parser dispatch through `main` and a
cache rebuild and readback using a stub scanner. The checkout lacks `reader`
and `plat`, so tests supply those two interfaces. The suite does not run a
capped child, a native decoder, or save-gate. The cache readback cases skip
when NumPy is unavailable.
