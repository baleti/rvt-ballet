# cxl-220 gzip partition integrity

## Severity 1. A truncated member is reported as a clean layout end

- Function `rvtballet.gzcheck.member_report`.
- Input. One complete gzip member, a 32-byte frame, and the first 10 or
  17 bytes of a second gzip member. Both variants include a complete gzip
  header with the expected signature.
- Expected `(1, [], 1)`. Member 0 is valid and member 1 cannot be read.
- Actual `(1, [], None)`. The loop requires 18 remaining bytes before
  entering, so it exits without setting the stop index. A caller that
  checks the report for errors gets the same result as for a clean layout
  end.
- Regression test `test_short_member_sets_stop_index` has two strict xfails.

## Coverage and observed behavior

`member_report` is a read-only reporter. The module supplies no inverse,
writer, edit API, or normalizer. Across 300 seeded cases, the tests use
stdlib gzip to encode and decode, then compare the report before and after
canonical re-encoding. They verify normalization idempotence, repeated
inspection, automatic versus explicit starting offsets, suffix-relative
indices, and independent CRC32 and ISIZE edits in either order and after undo.

The module docstring describes a 32-byte frame. The implementation also
searches for the next signature within a 512-byte window after each member
when the 32-byte position misses. The entire four-byte signature must fit
in that window, so a gap of 508 bytes is found and a gap of 509 bytes is
skipped. The tests assert this observed behavior.
