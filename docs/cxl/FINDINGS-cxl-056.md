# cxl-056 gzcheck docstring and comment audit

## Existing coverage

`member_report` is the only function in `rvtballet/gzcheck.py`. No existing
test in `tests/` imports or calls it. The new tests exercise it directly with
seeded, in-memory partition payloads.

## False, stale, or untestable claims

| Function | Claim | Observed behaviour |
| --- | --- | --- |
| `member_report` (module docstring) | Partition members are separated by 32-byte frames, and the walker only continues at that exact offset. | The 32-byte offset is preferred. If it lacks the magic, the walker scans from the previous trailer end. Synthetic gaps of 0, 31, 33 and 220 bytes are traversed. The exact-offset-only description is stale. |
| `member_report` (module docstring) | It stops without guessing, so the count is a lower bound. | Out-of-window members are omitted, including their checksum failures. Within the window, a valid gzip member embedded in synthetic frame data is counted, giving three for a fixture with two intended members. The count is a lower bound only if the matched headers really are member starts. The function has no independent frame metadata to resolve that ambiguity. |
| `member_report` (module docstring) | `stop_index` identifies the first member that could not inflate, and layout end and damaged deflate cannot be told apart. | Ordinary layout end gives `None`, while a candidate with invalid or unfinished deflate gives its zero-based index. A candidate whose deflate reaches EOF but whose trailer is too short also gives its index and is excluded from `members_seen`. A recognizable candidate with fewer than 18 bytes remaining is silently skipped. A stop index alone cannot distinguish the failure modes that produce one, and `None` can cover either ordinary layout end or a skipped candidate. |
| `member_report` (resync comment) | Resync uses the next magic within `MAXGAP`. | The fallback selects the first full four-byte magic in a 512-byte slice starting at the trailer end. A start at offset 508 is detected. Starts at 509 through 511 are inside the byte window but their magic straddles its end and is missed. Offset 512 is outside the window. A match at the preferred 32-byte offset bypasses the fallback even if there is earlier magic. |
| `member_report` (module docstring and resync comment) | `Partitions/N` holds gzip data with the stated structure. The 220-byte gap followed member 339 of a real 20 MB partition and raised coverage from 64% to 99.7%. | Synthetic 10-byte headers beginning with `1f8b0800`, raw DEFLATE, little-endian CRC32 and ISIZE trailers, and a 220-byte gap work. Actual Revit stream naming, layout across files, the cited sample and its coverage figures are unverified under the synthetic-only constraint. The function receives bytes without a stream name. |
| `member_report` (module docstring) | The 2026-11-01 c7x-rvtwrite edited SAVE AS accepted and carried a deflate-byte mutation, with two payload bytes changed. The walker was not yet wired into `save.py`, pending an owner decision. | A seeded stored-DEFLATE byte mutation is detected by CRC32 here. The historical SAVE AS outcome, two-byte observation and owner decision cannot be reproduced by this function. The checkout has no `save.py` and no caller of `member_report` outside the new tests, so the reference does not establish current integration in a full installation. |

The tests also confirm that CRC32 and ISIZE are checked independently, ISIZE is
the inflated byte count, both mismatches on one member yield one index, and
indexes are reported in zero-based walk order. A DEFLATE decoding error stops
the walk even when another complete member follows. This confirms the
unreachable-suffix behaviour of the exception handler. The suffix is skipped
by the walker, though its bytes are still present in the input.

## Confirmed bug

- **`member_report`, severity 1.** A good member, a 32-byte frame and the
  first 17 bytes of an empty gzip member end the payload. The final member
  still has the full magic and complete DEFLATE data, but is missing three
  trailer bytes. Expected `(1, [], 1)` to expose the truncated member.
  Actual `(1, [], None)` is indistinguishable from a clean one-member walk.
  The strict xfail records the expected damage report, and a passing test
  records the current result.
