# cxl-156 segedit mutation findings

The test file checks 21 single-source mutations across 18 distinct conditions.
Each case runs the same input and assertion against the stock module and a
temporary source copy with one replacement. A kill requires a different
returned value or a different `Refused` outcome. Unexpected exceptions in a
mutant fail the test. Payloads use seeded random bytes with explicit format
fields, and the tests use in-memory streams and no optional dependencies.

| Function | Condition | Input that kills the mutation |
| --- | --- | --- |
| `member_raw` | Exact gzip header | A changed header byte is refused. |
| `member_raw` | Header check is gated by `check` | The same changed header is accepted with checks disabled. |
| `member_raw` | DEFLATE must reach EOF | A non-final stored block delivers all the expected bytes and still is refused. |
| `member_raw` | No unused compressed bytes | A trailing byte after a complete DEFLATE stream is refused. |
| `member_raw` | CRC equality | A wrong CRC alone is refused. |
| `member_raw` | ISIZE equality | A wrong ISIZE alone is refused. |
| `member_raw` | Trailer validation is gated by `check` | A bad CRC is accepted with checks disabled. |
| `_walk` | End plus footer must fit | A member whose footer ends exactly at the payload end is accepted. |
| `_walk` | Stored length must be at least 26 | Length 25 is rejected even when the parser could read a matching footer. |
| `_walk` | Header and footer lengths must agree | A footer length one larger than its header is refused. |
| `_walk` | Missing gzip magic is refused early | A payload with no magic gets the specific missing-magic refusal. |
| `dirty_raws` | Edits must not overlap | Adjacent edits are accepted, and a one-byte overlap is refused. |
| `dirty_raws` | Replacement must fit in its member | An edit ending at the member boundary is accepted, and one crossing it by a byte is refused. |
| `dirty_raws` | Touched members absent from the edit map must be included | A touched-only member is returned with its original bytes. |
| `_frame_fields` | Stored X2 must match the original size and X1 | An X2 mismatch of one is refused. |
| `_frame_fields` | Original record walk must reproduce X1 | An original record length one byte too large is refused even with matching X2. |
| `_frame_fields` | New record count must match X1 | An edit that would break the record chain is refused. |
| `_frame_fields` | New member size must fit the normal ceiling | 131071 bytes are accepted, and 131072 bytes are refused. |

## Surviving and untested conditions

All 21 executable mutations were killed. One additional condition could not
be isolated through the supported joined offsets. In `dirty_raws`, deleting
the zero-length insertion check at the end of the selected member has no
observable effect for an in-range offset. `Joined.member_of` uses
`bisect_right`, so an internal boundary selects the following member, and EOF
selects a sentinel for which the preceding bounds lookup already fails. A
mock that assigns the boundary to the previous member would change that
contract. The table covers the targeted subset of the module. Optional decoder,
ECC, and savegate integrations were not exercised.

## Confirmed defects

- `Session.new_stream_pages([], 0)` should yield no pages. It raises
  `IndexError` when looking up the first patch. An empty patch list can occur
  when fit mode filters out members whose raw bytes stayed unchanged.
  Severity 2 (a save aborts before writing).
- `_pwrite_stream` reports four bytes written when an injected
  `os.pwrite` writes only two. It should write the remainder or raise an
  error. Severity 1 (partial data is written and reported as complete).
  This test covers the helper. It does not claim the default output verifier
  accepts a partial write.

Both defects have strict expected-failure tests.

Verification used `python3 -m pytest -q -p no:cacheprovider tests/test_cxl_156_segedit_mutation.py`.
