# cxl-286 gzcheck sequence findings

## Severity 1: A truncated member is silently omitted

- Function: `rvtballet.gzcheck.member_report`.
- Input: One valid gzip member, a 32-byte frame, and a second member
  truncated to 10-17 bytes so that its gzip header is still present.
- Expected: `(1, [], 1)`, identifying the second member as the first
  member the walker could not inflate.
- Actual: `(1, [], None)`, the same report as ordinary layout exhaustion.
  The 18-byte minimum in the loop condition excludes the truncated member
  before checking its signature, so the damage goes unreported.
- Regression test: `test_reports_truncated_member_at_frame_boundary`
  is a strict xfail.
