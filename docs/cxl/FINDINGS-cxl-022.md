# cxl-022 judge_batch findings

## Severity 1 - Explain can silently pass an output missing an element

In `tools/rvt_judge1.py`, `judge_batch` receives synthetic guest dumps for
one case with no allowed edits. The control has elements 1 and 2. The output
has a different hash for element 1 and omits element 2. With explain enabled,
a second control dump proves element 1 is volatile.

Expected: code 1 (FAIL) for undeclared missing element 2.

Actual: code 0 (PASS). The explain branch checks volatility for the shared
element IDs with differing hashes and overwrites the verdict, losing the
missing-element failure. The regression test uses strict xfail.

## Retry and cleanup behavior

`guest_run` retries a timed-out job that yields no result, up to three
attempts. After exhaustion, `judge_batch` returns code 3 (INFRA) for the
affected case and continues the batch in input order. Guest cleanup is
requested after each attempt and stale local downloads are removed before
fetching. The batch retains diagnostic logs and verdict reports in the
caller-owned work directory.
