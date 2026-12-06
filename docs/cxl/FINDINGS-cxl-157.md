# CXL-157 segedit integration findings

## Fit save crashes when every requested edit is a no-op

- **Function** `Session.new_stream_pages`, reached through `apply_ops(..., mode="fit")`.
- **Input** A synthetic 2026 compound file with two integer parameters. Both operations set the parameters to their stored values.
- **Expected** Save As publishes a byte-for-byte copy and preserves the source. The fit writer explicitly preserves compressed bytes for unchanged members.
- **Actual** `Session.build` filters out both unchanged members, leaving an empty patch list. `Session.new_stream_pages` indexes `patches[0]` and raises `IndexError` before publishing the destination. The regression test is marked strict xfail.
- **Severity 2** Save As is unavailable for this input. The source remains intact.

## Coverage

The test runs 100 seeds through the public Save As entry point, alternating fit and shift. It uses actual CFB files assembled in memory, a shuffled sector chain, a full page and a short tail page, and four gzip members. The real `stable.cfb_check` and `gzcheck.member_report` validate the container and gzip run. A separate checker verifies the page trailers, gzip content, record bytes, segment frames, raw suffix, and all bytes outside the partition stream.

The Revit schema decoder, product validator, compressor, and ECC dependencies are absent from the checkout. The test supplies a synthetic integer-record decoder, minimal validation hooks, a stdlib deflate encoder, and SHA-256 page trailers. It exercises the real sector reader, edit and write logic, readback verification, and publication. Revit format compatibility and in-place Save are outside this coverage.

The failure injection raises from the ECC boundary during verification of the second rewritten page. At that point the changed temporary file exists and the destination is absent. The test verifies cleanup and compares both the source bytes and operation dictionaries with their original values.
