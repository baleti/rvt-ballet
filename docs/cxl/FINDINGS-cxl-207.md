# Fastquery error paths

The new tests exercise all explicit raises and except clauses in public
functions and methods in `rvtballet/fastquery.py`. They also exercise the CLI
handlers in `_main` through `main`, including retries, final failure, trace
mode, and interruption after output has been buffered. Existing tests already
cover the ordinary CLI error statuses and `_sid` conversion failures.

## Confirmed defect

**Severity 1. `inflate_run` silently accepts a damaged compressed member.**
A segment with an invalid DEFLATE block type, a zero trailer CRC, and at least
34 stored bytes should be listed in `bad_out`. Both exception handlers replace
the failed decode with empty bytes, whose CRC is also zero. The call returns
empty bytes and records a decoded length of zero, but leaves `bad_out` empty.
The worker can therefore omit the member from its damage count, and the query
can report an incomplete answer as clean. Strict expected-failure cases
reproduce this in zlib-only mode and in the zlib fallback from the libdeflate
path. The test uses a native-library stub and real zlib.

## Remaining branches and swallowed exceptions

- `_setup` has two private handlers that were not executed. Its imports require
  the staged reader and decoder stack, including `rvtballet.elemindex`, which
  is absent from this checkout. Tests that need a schema inject in-memory
  setup state.
  - The old-descriptor `os.close` handler suppresses `OSError` and clears the
    stored descriptor. This can hide a cleanup failure.
  - The `es_load` handler catches all `Exception` and substitutes an empty
    element-schema map with no diagnostic. A read or parse failure can therefore
    look like absent metadata. Its effect on decoded records was not verified.
- `_sid` catches all `Exception` from integer conversion and returns `None`.
  This can hide malformed decoded category or owner IDs. The existing
  `test_sid_signed_window` already exercises invalid conversions.
- `_libdeflate` silently tries the next library after `OSError`, and `_winit`
  silently skips allocator tuning after `Exception`. The new tests exercise
  both fallbacks. These handlers affect backend selection or tuning.
- There are no bare `except:` clauses. The bare re-raises in `_main` are
  exercised by the interruption and trace-mode tests.
