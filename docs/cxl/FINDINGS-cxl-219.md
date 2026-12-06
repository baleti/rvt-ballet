# gzcheck error paths

`member_report` is the module's only public function. It has no explicit
`raise` statements and one `except zlib.error` clause. A reserved DEFLATE
block type triggers the clause after one valid member. The test checks
the native exception type and message directly through zlib, then checks
that `member_report` returns `(1, [], 1)` even with a valid third member
present. All explicit raise and except branches are accounted for.

There are no bare catches. The zlib handler discards the error message
and stops scanning. The stop index signals the failure, but a caller
that checks only the bad-trailer list can miss the damage and any
unchecked members that follow. Injected `OSError`, `PermissionError`,
and `KeyboardInterrupt` propagate with their messages intact. The
function takes an in-memory payload and has no file I/O.

The tests also cover incomplete DEFLATE data, a short trailer after
complete DEFLATE data, and CRC32 and ISIZE mismatches. The docstring
describes a walk across 32-byte frames. The code also searches for the
next magic within a bounded window when the expected offset misses.
The trailer tests exercise this resynchronization with 40-byte frames.

## Confirmed bug

- **Severity 1.** In `member_report`, a valid member followed by a
  32-byte frame and the first 17 bytes of a second gzip member returns
  `(1, [], None)`. The second member has intact magic at the expected
  offset. The expected report is `(1, [], 1)`, with member index 1 as
  the stop index. The loop's 18-byte minimum skips the recognizable
  truncated member and returns a clean report. The regression test is
  marked as a strict expected failure.
