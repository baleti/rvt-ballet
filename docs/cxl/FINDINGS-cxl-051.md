# cxl-051 fastinfo type robustness

The compatibility API was exercised with seeded synthetic stream data, malformed
records, and invalid paths. Expected failures are strict and limited to the
observed exception type or to the assertion that checks silent bad data.
Severity 1 denotes silent wrong data. Severity 2 denotes an unhandled input
error with no observed damage or silent wrong result.

| Severity | Function and input | Expected | Actual |
| --- | --- | --- | --- |
| 1 | `project_information` with a valid in-memory ZIP and a string `names="XProjectInformationX"` | Return empty metadata or reject the malformed stream list | The substring match authorizes the lookup and returns an author. |
| 1 | `_plausible` with a value just above the unsigned 64-bit range and width 8 | Reject an ID that cannot be encoded in that width | The conversion subtracts the modulus once, producing a small integer that passes validation. |
| 1 | `_reduce` with a Level origin supplied as text, bytes, or a mapping | Reject the origin as a malformed coordinate sequence | The function emits a list of characters, byte integers, or mapping keys as the origin. |
| 1 | `elements_from_index` with one ID and an empty category array from a stub cache | Reject the cache or return the cache-miss sentinel | Returns arrays with incompatible lengths under the normal result keys. |
| 2 | `basic_info` with a scalar or built-in container as the receiver, or a non-bytes stream result | Report an input or stream error | Missing `openstream` or `find` raises `AttributeError`. A text result raises `TypeError` when searched for a bytes marker. |
| 2 | `project_information` with `None`, numeric values, or bytes for `names` | Return empty metadata or reject the input with a validation error | The membership test raises `TypeError` before the stream error handler. |
| 2 | `_sc` and `_plausible` with a list, mapping, or `None` value, or a noninteger width | Report a validation error | Integer conversion or shift arithmetic leaks `TypeError`. |
| 2 | `_reduce` with non-record values, invalid class types, nonmapping fields, or scalar origins | Report a validation error | Subscription, prefix matching, field lookup, or origin conversion leaks `TypeError`, `AttributeError`, or `KeyError`. |
| 2 | `file_info` with `None` or empty text, bytes, or list | Report an invalid path or container | OLE initialization leaves an unset directory root and directory traversal raises `AttributeError`. |
| 2 | `file_info` with a mapping, NaN, or an oversized integer as the path | Report an invalid path | OLE delegates the value to its file opener, which raises `TypeError`. |
| 2 | `scan` with `None`, lists, mappings, or numeric values as the path | Report an invalid path | The delegated setup reaches `os.open` and raises `TypeError`. |
| 2 | `elements_from_index` with a scalar, sequence, or incomplete mapping returned by a stub cache | Reject the cache or return the cache-miss sentinel | Subscription of required columns leaks `TypeError` or `KeyError`. |

The exception expectations come from the implementation and its I/O and numeric
operations. The shim itself does not declare a general malformed-input exception.
The native decoder and persistent index implementation are absent in this
checkout. The tests exercise history parsing through a synthetic decoder result,
index behavior through a stub, and scan setup through the actual OLE rejection
boundary. The scan forwarding test records the current behavior for `progress`
and extra keywords. The per-call timer and Python filesystem audit guard apply
during these calls. No tested call timed out or attempted a write outside
`tmp_path`.

Verification used `python3 -m pytest -q -p no:cacheprovider tests/test_cxl_051_fastinfo_typefuzz.py`.
Result on this checkout was 113 passed and 120 xfailed.
