# cxl-006-segedit-gzmember findings

## Fit-mode no-op crashes during page generation

- **Function** `Session.new_stream_pages`, called by `Session.write` and
  `save_in_place` after `Session.build('fit')`.
- **Input** Apply a same-length record edit to a stored-block member in fit
  mode. Open a new session on the resulting bytes and set the same record
  body again. The second build returns an empty patch list and a zero delta.
- **Expected** Page generation yields no pages and the payload stays
  byte-identical.
- **Actual** Page generation indexes `patches[0]` and raises `IndexError`.
  The strict expected failure is
  `test_repeated_fit_edit_can_generate_pages`.
- **Severity 2**. A valid idempotent save fails before any pages are written.

## Coverage

The 240 fixed-seed cases exercise shift and fit splicing, including edits in
multiple members, size changes in shift mode, byte-identical untouched members,
and repeat edits. Targeted cases cover corrupt trailers, bytes after the final
DEFLATE block, truncated DEFLATE, cross-member replacements, insufficient
padding, and growth at and above the 131071-byte re-split limit. The tested
cases showed no silent truncation or corruption.

The tests run the real frame walk, edit, build, and page-splicing code on
in-memory payloads. The source-only checkout uses a zlib encoder double and an
identity page-ECC double. Exact-size cases use stored-block source members.
Production DEFLATE padding, page parity, and CFB I/O are outside this coverage.
