# cxl-163 stable integration

## Severity 1 - Rejected guarded reads can publish an answer

- Function `rvtballet.stable.run` in guard mode.
- Input uses the seeded synthetic CFB from
  `test_late_change_suppresses_answer`. The callback reads metadata with
  `rvtfile.basic_info` and checks gzip members with `gzcheck.member_report`.
  A simulated save updates the source mtime after the callback emits its JSON
  report and before the closing fingerprint. The source bytes stay identical.
- Expected exit 75 with a retry diagnostic and no answer delivered to the
  caller's output callback.
- Actual exit 75 with the retry diagnostic and a JSON answer already delivered.
  A caller consuming only the answer can silently accept the result of a read
  that the guard rejected.
- The regression uses a strict expected failure.

## Coverage

The integration suite exercises 100 seeded inputs through `stable.run`, split
evenly between guarded reads and snapshots. The checker compares reported
metadata with the generated values and validates each member independently
with the standard library's gzip reader. A sibling failure after metadata has
been read checks that both modes withhold the answer, preserve source bytes
and clean up temporary artifacts. The suite uses `pytest.importorskip` for
the optional `olefile` CFB reader.
