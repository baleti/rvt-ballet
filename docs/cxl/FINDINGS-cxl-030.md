# cxl-030 segedit type fuzz findings

## Severity 1

| Function and input | Expected | Observed |
| --- | --- | --- |
| `verify_output`, finite expected move with an all-NaN decoded origin | Refuse a non-finite origin before treating the output as verified. | Returns a successful move readback. The tolerance comparison is false for each NaN component. The test substitutes the decoded record and origin bytes while running the real verifier. |
| `_pwrite_stream`, offset -1 and one byte | Refuse before writing any bytes. | The negative sector index wraps to the last sector and the write changes padding outside the logical stream. |
| `Session.dirty_raws`, edit at offset -1 | Refuse before computing replacements. | The sole member is selected via negative indexing and a replacement is returned under member key -1. |
| `Session.build`, malformed mode such as `None`, NaN, or bytes | Refuse unsupported layout modes. | Accepts the invalid value and stores it in the report. Mode checks send it down the non-fit path. |
| `_frame_fields`, same-length text in place of raw bytes | Refuse text before computing binary frame metadata. | Returns plausible X1/X2 values because equal lengths bypass the record walk. |
| `clean_mark` and `clean_known`, key `not-a-digest` | Refuse invalid digest keys. | Creates a marker and reports the invalid key as known clean. |

| `SegPart.stored`, negative start with bytes present in sector padding | Reject the start or return an empty read. | Returns bytes from the padding of the final physical sector. |
| `SegPart.stored`, `SegPart.payload`, `SegPart.page_len`, `SegPart.page_cap`, `Joined.get`, `Joined.member_of`, `Session.member_hs`, NaN | Reject an invalid offset or index. | Returns empty bytes, final-page dimensions, the end-of-stream member sentinel, or the normal header width. |

## Severity 2

These cases abort with implementation exceptions.

| Function and input | Expected | Observed |
| --- | --- | --- |
| `_check_page_bytes`, byte string supplied as page list | Refuse invalid page-list types. | Treats bytes as integer page indices, then raises `IndexError` while comparing a bogus page. Nonempty strings and scalar variants leak `TypeError`. The failure aborts validation. |
| `SegPart.member_raw`, `frame_before`, `frame_after`, huge or negative out-of-range member number | Clean refusal. | The member lookup leaks `IndexError`. |
| `SegPart.member_raw(check=True)`, invalid raw deflate block | Refuse a damaged member. | Leaks `zlib.error` before checking CRC/ISIZE. A CRC mismatch with decodable deflate does raise `Refused`. |
| `occurrences_in`, seeded bytes in place of member indices | Clean refusal. | Iterates the byte values as member indices and leaks `IndexError`. |
| `_pwrite_stream`, huge stream offset | Clean refusal. | Leaks `IndexError` from the sector chain. |
| `_validated`, `_apply`, `apply_ops`, `save_in_place`, malformed operation batches | Clean refusal at the operation boundary. | Scalars and malformed iterable entries leak `TypeError` before validation or dispatch can finish. |
| `Session.set_num`, `_guards_geom`, `_apply_geom`, mappings with missing fields | Clean refusal. | Required-key lookup leaks `KeyError`. Non-mapping numeric operations leak `TypeError` in `set_num`. |
| `Session.new_stream_pages`, empty patches or malformed patch containers | Yield no pages for an empty sequence or cleanly refuse invalid inputs. | Indexes the first patch unconditionally. Empty input leaks `IndexError`, a mapping leaks `KeyError`, and other malformed containers leak `TypeError`. |
| `Session.write`, valid fresh destination with no edits, and `apply_ops`, empty edit batch | Handle a no-op or refuse it before page generation. | Empty patches reach `new_stream_pages` and leak `IndexError`. |
| `Session.write`, bytes or `Path` destination with a completed build | Accept filesystem paths or refuse them consistently at the boundary. | The initial path checks accept them, then concatenation of the temporary suffix leaks `TypeError`. |
| `group_and_option`, text or mapping supplied as element IDs | Clean refusal. | Passes characters or mapping keys to record lookup and leaks `struct.error`. |
| `main`, a mapping, bytes, NaN, or integer inside argv | Report a CLI usage error. | Argument parsing leaks `KeyError` or `TypeError`. |

## Scope

The tests use seeded bytes, a synthetic single-member sector stream, and in-memory substitutes at the CFB directory, schema, ECC, and product boundaries. They exercise real segment parsing, deflate checks, sector I/O, and verifier logic where available. NumPy-dependent cases skip if NumPy is missing. Real Revit files, multiprocessing scans, and enabled savegate commits are outside this checkout's test coverage. Direct Python argument failures at the path, indexing, arithmetic, or struct boundaries are distinguished from exceptions leaking through higher-level calls.
