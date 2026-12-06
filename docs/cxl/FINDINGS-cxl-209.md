# cxl-209 segedit error paths

The tests exercise explicit raises and exception handlers through reader, edit,
layout, verification, copy, in-place save, product, and CLI entry points. Binary
payloads are seeded, with format constants encoded where the reader expects
them. Temporary files contain synthetic sector or payload bytes. Directory/FAT,
decoder, encoder, and savegate doubles supply data or faults at dependency
boundaries. The verifier tests use NumPy via pytest.importorskip and reached all
their cases in this checkout. The suite does not establish compatibility with
real project files or validate the external decoder, ECC, or savegate implementations.

## Branches not reached

- Session.build, "fit layout changed the payload size" (line 542). Fit checks
  each encoded member's length against its original length before appending a
  patch. The remaining patches replace the 12-byte frame fields and 4-byte
  footer field with bytes of the same lengths. Reaching nonzero delta would
  require violating those invariants, for example by replacing the compressor
  with an object that reports inconsistent lengths.
- The three private dispatcher/validator raise sites in _validated and _apply
  already have focused coverage in tests/test_q10_seg_validate.py. The new
  suite leaves those cases there to avoid duplication.

The "destination is the source" guard in Session.write is reachable when both
arguments name the same missing path. An existing source at the destination
instead triggers "destination exists" first. Post-commit restore success and
failure are tested with injected commit/hash outcomes through the savegate
boundary, with no real backup service.

## Strict xfails

| Function | Synthetic input | Expected | Actual | Severity |
| --- | --- | --- | --- | --- |
| group_and_option | Known element ID at an ElementGroup tag and a decoder raising OSError | Refused with a diagnostic identifying the unreadable group | Returns empty membership and can let an in-place edit bypass the group guard | 1, wrong data returned silently |
| Session.new_stream_pages | Empty patch list from an edit that has no byte changes, delta zero | Yield no pages | IndexError before iteration can finish | Save failure |
| clone_file | Range copy unavailable and plain copy stops after one byte | Raise OSError and leave no destination | Raises "short copy" and leaves a one-byte file when called directly. Session.write cleans up its own temporary clone | 1, damaged file written |
| Session.write / _pwrite_stream | A sector write reports one byte written with verification disabled | Detect the short write and discard the temp, or complete the write | Counts the entire slice as written and publishes an incomplete edit | 1, damaged file written |
| save_in_place | KeyboardInterrupt after writing the temporary file, followed by persistent PermissionError removing it | Remove the temporary file or surface the cleanup failure | Re-raises the interrupt and silently leaves the temporary output | Cleanup failure |

## Exception handling and data integrity

- There are no bare except clauses. The broad BaseException handler in
  save_in_place re-raises the original exception after cleanup. Its nested
  OSError handler suppresses both an already-removed temp and a persistent
  removal failure. Session.write can instead mask its original exception if
  its final os.remove fails.
- Ctx suppresses all ordinary exceptions while loading extensible-storage
  schemas and uses an empty schema map. Session.year converts ordinary
  version-read errors to None. The latter disables fit mode, while the former
  can hide a malformed or unreadable schema.
- Session._decode retries ordinary exceptions with a wider window when
  possible and re-raises on exhaustion. Session.trace skips every ordinary
  decoder exception, so a corrupt candidate may be skipped in favor of a later
  candidate or reported only as a missing decodable record.
- partition_of skips refused partition opens and refused traces. If a
  readable partition has the only successfully decoded copy, the search
  cannot establish uniqueness in the skipped partitions.
- group_and_option treats an absent group schema tag as no group scan and
  skips every ordinary group decode exception. Its docstring promises Refused
  for unreadable data. The strict xfail captures the safety consequence.
- clone_file suppresses reflink and range-copy OSErrors to retry via other
  copy methods. The final length check catches short fallback copies, and the
  original reflink/range-copy diagnostic is discarded.
- product_save records Refused text in the fallback dict and returns None to
  its caller. main prints "nothing written" for every Refused, including a
  post-commit verification mismatch whose restore attempt failed. The
  in-place exception itself retains the restore failure and backup reference.
