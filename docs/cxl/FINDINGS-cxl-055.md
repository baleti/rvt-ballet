# cxl-055 gzcheck findings

## Truncated member leaves no stop index

`member_report` receives one valid member, a 32-byte frame, and the first
17 bytes of a second member with intact gzip magic. The expected report is
`(1, [], 1)` because member 1 cannot be inflated. The actual report is
`(1, [], None)`. The loop requires at least 18 bytes before checking the
signature, so the damage is silently omitted from the report.
Severity 1. A damaged payload yields no integrity warning. The tests assert
the current result and record the expected result as a strict xfail.

## The walk resynchronizes beyond the documented 32-byte frame

`member_report` receives three members separated by gaps of 32 and 508
bytes. Members 1 and 2 have bad CRC32 and ISIZE trailers respectively.
The module docstring's 32-byte walk implies `(2, [1], None)`. The actual
report is `(3, [1, 2], None)` because the last signature fits entirely
within the 512-byte search window. With a 509-byte gap the signature
crosses the window boundary and the walk leaves the next member unvisited.
This is a documentation mismatch. The tests assert the current behavior.
