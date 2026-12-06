# CXL-275 segment editor boundary findings

## Severity 1

| Function | Synthetic input | Expected and observed |
| --- | --- | --- |
| `SegPart.__init__` | A 512-byte sector whose FAT entry links to itself, with a 1023- or 1024-byte declared stream | Refuse a cyclic chain before parsing the stream. The constructor appends sector 0 twice and accepts it as sufficient storage. The 1025-byte control is refused as too short. |
| `SegPart._walk` | Matching stored-length fields of 26 or 27, below the minimum 28 bytes for a gzip member plus its segment footer | Refuse the impossible member. The walk admits it into the member table. This is an index-time verdict, before checked inflation. |
| `Session.dirty_raws` | Replacement starting at -1, or a replacement of length -1 at offset 0 | Refuse invalid edit coordinates. The negative offset selects the final member via Python's negative indexing. The negative length acts as an insertion. These cases exercise the internal edit list directly. |
| `_pwrite_stream` | A four-byte write split across two sectors, with the OS returning 0 or 1 for each two-byte call | Finish the writes or report failure. The helper advances by two each time and returns four while the sink still contains unwritten bytes. A caller using `Session.write(verify=False)` can commit this result. |
| `verify_output` | Intended and read-back dirty bytes agree with one another but each differs from the source outside all declared spans. Member sizes are 299999, 300000 and 300001. | Refuse at all three sizes. The 299999-byte control refuses, while at 300000 and above the verifier skips the span comparison and returns success. The test injects writer intent to isolate the verifier's independent check. |
| `verify_output` | Move readback has a NaN origin component where a finite origin is expected | Refuse the invalid coordinate. The comparison `abs(error) > 1e-9` is false for NaN, so verification returns success. |
| `group_and_option` | A signed design-option value of -1 | Omit the negative sentinel from membership reasons. The digits-only parser strips the sign and reports design option 1, yielding a false membership verdict. |

## Severity 2

These cases abort or leak an exception. The tests do not demonstrate a damaged file being committed.

| Function | Synthetic input | Expected and observed |
| --- | --- | --- |
| `Session.ids_occ` | Element ID -1, 32-bit IDs at or above 2**32, or 64-bit IDs at or above 2**64 | Refuse the out-of-range ID. The unsigned `struct.pack` call leaks `struct.error`. |
| `Session._legacy_check` | Last byte missing from the first frame's X2 field | Refuse the truncated frame. `struct.unpack_from` leaks `struct.error`. This directly exercises the frame consumer with a short read. |
| `Session._decode` | Three bytes available for a long record's four-byte length | Refuse the short header. The unpack before the decode retry loop leaks `struct.error`. Higher-level `trace` catches decode exceptions. |
| `Session._modify` | A 14- or 15-byte record with a 16-byte header size, for both long and short stamps | Refuse the undersized record. The unsigned record-length pack leaks `struct.error` before edits are recorded. |
| `Session.dirty_raws` | Offset at EOF (16) or beyond in a two-member joined buffer | Refuse the out-of-range edit. Lookup selects the EOF sentinel and the subsequent boundary lookup leaks `IndexError`. |
| `Session.new_stream_pages` | Empty patch list emitted by a fit build when a touched member is unchanged | Yield zero pages. Unconditional indexing of the first patch leaks `IndexError`. |

## Coverage and limits

The source audit included integer and float literals, comparisons, arithmetic and shifts, struct formats, and byte slices. The suite covers the following boundary families. Extreme values use small backing buffers or simulated I/O lengths where a real allocation would be impractical. Fixed-format byte fields and zero padding use their required wire values, with seeded random payloads.

| Area | Boundary families exercised |
| --- | --- |
| CFB and page I/O | FAT index and chain capacity, 4096-byte mini cutoff, 512/4096-byte sectors, 65249 stored and 64896 payload bytes, partial pages, patch page crossings and zero-tail growth, and short writes |
| Segment framing | Initial 4096-byte probe, 44/32-byte frames, 24/34-byte lookback, 10-byte gzip header, 8-byte gzip trailer and footer, 26-byte parser minimum versus 28-byte wire minimum, declared stored length, CRC and ISIZE |
| Joined scan and decode | Cache default 64, 400-member parallel threshold, default/maximum worker selection and chunk calculation, 32/64-bit element IDs, record-end guard, 64-byte lookback, 1 MiB initial window, 16 MiB retry, 2**26 length gate and 8-byte retry margin |
| Record edits and encoding | Long and short record stamps, header widths, record links, legacy X1/X2 arithmetic, 16-bit zone tag bounds, 1000000-byte zone limit, signed 32-bit parameter values, overlap/EOF and 131071/131088 split thresholds, fit years and exact compressed fit |
| Verification and save | Page exclusion ranges, 16 MiB compare stride, 300000-byte span cutoff, 1e-9 move tolerance, design-option threshold, 4 MiB copy fallback, version alignment/width and 150 MiB dependents gate |

The source-only checkout lacks the product editor and companion format libraries. In-memory doubles isolate their interfaces. The tests do not certify real ECC, schema parsing, geometry transforms, or savegate transactions. Fixed offsets exercised through layouts are not all independently varied. CLI/report formatting, savegate diagnostic slices and its retention count, and every individual geometry trace/parameter-width branch do not have dedicated sweeps. Existing Joined and occurrence tests already cover ordinary serial matching, overlap and cross-member matching, and were not copied into this file.
