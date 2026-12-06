# cxl-285 gzip boundary findings

## Confirmed defects

| Function | Synthetic input | Expected | Actual | Severity |
| --- | --- | --- | --- | --- |
| `member_report` | Valid first member, then a gap of 509, 510, or 511 bytes and a complete second member with a bad ISIZE | `(2, [1], None)`. The second member starts within the 512-byte search range. | `(1, [], None)`. The exclusive end passed to `bytes.find` must also contain the entire four-byte signature, so 508 is the last searchable start. | 1, silently misses a bad trailer |
| `member_report` | Valid first member, a 32-byte frame, and 4, 5, or 17 bytes of a second member beginning with the full signature | `(1, [], 1)`. The known next member cannot be inflated. | `(1, [], None)`. The 18-byte entry guard bypasses the stop assignment. The remaining-length sweep also records the same guard behavior for a truncated first member. | 1, silently misses a truncated member |

The gap expectation treats 512 as an exclusive bound on the **start** of the
signature. The source comment says "within MAXGAP" and does not say whether
the entire signature has to fit. A gap of 512 or 513 remains outside the
expected start range.

## Sweep coverage

- The tests cover the four signature bytes, automatic and explicit starts,
  the 10-byte header, the 18-byte entry guard, the 20-byte minimum complete
  member, and the 8-byte trailer and its end-of-buffer check.
- The tests cover raw DEFLATE with the configured `-15` window, neighboring
  power-of-two payload sizes and a wrapped-stream rejection, plus zero-based
  member counts, bad indices, and stops on malformed or incomplete DEFLATE.
- Frame cases include contiguous members, the 32-byte fast path, the
  observed 220-byte frame mentioned in the source, and the 512-byte resync
  limit with the effective 508-byte cutoff.
- The two little-endian unsigned 32-bit fields are checked for equality
  and mismatch, including signed and unsigned boundaries representable on
  the wire. Oversized integer starts are passed directly and refuse
  cleanly. The ISIZE mask is exercised with a substituted logical length
  to cover wraparound without a multi-gigabyte allocation. Negative ISIZE
  values and values above `0xffffffff` have no on-wire representation.
- The module has no page or sector sizes, division, remainder, or shift
  operations. Historical counts, dates, percentages, and file sizes in
  comments have no effect on the walk.

No `struct.error`, `OverflowError`, or `MemoryError` escaped in the
bounded cases. Actual decompression under memory exhaustion was outside
this sweep.
