# cxl-005-stable-guard-props

## cfb_check accepts a missing directory chain

Severity 1. A damaged compound file is accepted.

- Input. A synthetic version 4 CFB with an intact FAT, directory sector, and
  stream. The header's first directory sector field at byte offset 48 is set to
  ENDOFCHAIN (0xFFFFFFFE).
- Expected. `cfb_check` raises `Damaged` because the header must point to the
  directory chain containing the root entry.
- Actual. `cfb_check` returns `None`. It skips directory validation when the
  field contains a reserved sector ID, even though the directory is mandatory.
- Regression test. `test_cfb_rejects_missing_directory_chain` is marked as a
  strict expected failure.

The snapshot test restores the source bytes and mtime during the first copy,
then checks that the destination digest forces a retry despite matching source
fingerprints. The tests also cover the sampled and full hash modes at size
boundaries, sparse growth, timestamp-only guard rejection, side-file expiry,
the stale snapshot age cutoff, and zero-tail and truncation checks on version
4 CFBs.
