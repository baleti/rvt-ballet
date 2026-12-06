# RVT expectation checker robustness findings

All cases use synthetic data. The VM subprocess and retry waits are stubbed.
The cache write tests exercise the real filesystem under pytest's temporary
directory. Each checker call has a two-second POSIX alarm. There are four public
functions and no private helpers in the module.

The docstrings specify no exception classes. The tests use the contracts visible
at the call sites: numeric conversion can raise `ValueError`, opening an invalid
path can raise `OSError` or a boundary `TypeError`, and the subprocess can raise
`TimeoutExpired`. Exhausted retries exit with status 3. The retry test records
the implementation's default of six attempts, compared with four in the
docstring.

## Severity 1

| Function | Synthetic input | Expected | Actual |
| --- | --- | --- | --- |
| `evaluate` | Empty dict, text, or bytes as the expectation list | Reject the invalid container | Returns `(0, 0)` and emits no verdicts, which gives the CLI a successful exit status when it reaches this result |
| `evaluate` | Move with four displacement components `[0, 0, 0, 1]` and unchanged locations | Reject the malformed three-dimensional displacement | Reports PASS after checking the first three components |
| `parse_loc` and `evaluate` | Full identity source transform and output transform `X=1 Y=0 Z=0`, expected rotation 0 degrees | Reject the truncated basis or fail validation | The parser accepts the truncated basis and the comparison reports PASS using only the paired components |
| `parse_loc` and `evaluate` | `RB 19 missingness` as the output for an absence check | Reject the malformed marker or fail validation | Parses it as a missing element and reports PASS |
| `evaluate` | `Changed` parameter with explicit target `""` and displayed text changing from `a` to `b` | Require the supplied target or reject it | Reports PASS because the empty target skips the equality check |
| `run` | Successful subprocess text containing `RB malformed` and `RESULT ok` | Keep malformed protocol data out of the cache | Writes a cache file because the output contains the substring `RB ` |

## Severity 2

| Function | Synthetic input | Expected | Actual |
| --- | --- | --- | --- |
| `parse_loc`, `parse_par` | Nonempty random bytes, or `None`, lists, dicts and numbers | Handle or explicitly reject invalid text inputs | Nonempty bytes leak `TypeError` from the text regex. Other non-text values leak `AttributeError` from `splitlines`. Empty bytes return an empty mapping. |
| `evaluate` | `None`, numbers, or nonempty text/bytes as the expectation list | Explicit rejection | Iteration or entry lookup leaks `TypeError` |
| `evaluate` | `None`, empty dict or bytes as readbacks, list as the location map, or `None` as the callback | Explicit rejection | Readback access leaks `TypeError`, `KeyError`, or `AttributeError`. Calling the invalid callback leaks `TypeError`. |
| `evaluate` | Empty or `None` move displacement, text/bytes rotation angle, or angle `1 << 1250` | Reject the bad displacement or angle, or report a failed verdict | Leaks `IndexError` for the short displacement, `TypeError` for the wrong types, and `OverflowError` when converting the huge angle for `math.remainder` |
| `evaluate` | A String expectation with a random bytes value and a valid readback | Reject the non-text expectation or report a failed verdict | Leaks `TypeError` from `ord` because bytes iteration yields integers |
| `run` | `None`, bytes, lists, dicts, or numbers in the tool, ID list, or year | Explicitly reject the wrong type | Leaks `AttributeError` at the cache-key `encode` call |

Each finding is covered by a strict expected-failure case. VM protocol behavior
and production cache contents were outside this synthetic test.
