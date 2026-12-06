# cxl-054 gzip validation findings

All findings concern `rvtballet.gzcheck.member_report`, the module's sole
function. It documents a report tuple and no escaping exception types.
The implementation translates `zlib.error` to a stop index.

| Input | Expected | Actual | Severity |
| --- | --- | --- | --- |
| Valid first gzip member, a 32-byte frame, then 4, 10, or 17 bytes of a second member beginning with gzip magic | `(1, [], 1)` to flag the incomplete second member | `(1, [], None)`. The 18-byte loop minimum bypasses the stop-index logic. | 1 |
| Valid gzip member with `start=-1`, `10**100`, NaN, or either infinity | Reject or explicitly flag an invalid offset | `(0, [], None)`. The loop predicate suppresses the walk, so the caller receives a clean-looking report without any validation. | 1 |
| Empty list payload with `start=0` | Reject or explicitly flag a non-binary payload | `(0, [], None)`. The explicit offset bypasses `find` and the length check returns a clean-looking report. | 1 |
| Default start with `None`, a list, a dict, an empty memoryview, or a negative, huge, or NaN numeric payload | Handle the unsupported input or reject it at the argument boundary | An undocumented `AttributeError` escapes from the `payload.find` lookup. | 2 |
| Default start with empty, Unicode, or long text payload | Handle or reject text at the argument boundary | An undocumented `TypeError` escapes when `str.find` receives a bytes signature. | 2 |
| Valid member with a list, dict, bytes, text, or in-range fractional start | Handle or reject the offset at the argument boundary | An undocumented `TypeError` escapes from the position comparison or slice. | 2 |

The offset checks assume that negative positions and positions beyond the
payload are invalid. The existing documentation does not define offset bounds.
The suite records the current empty report at an offset exactly at the end.

An ordinary layout end leaves `stop_index` as `None`, though the module
description groups layout end with inflate failure. Resynchronization can
also reach a member after a non-32-byte frame. The tests assert both observed
behaviors. All test payloads are synthetic and in memory. The tests use a
two-second POSIX timer and block audited filesystem mutations during each call.
