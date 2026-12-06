# cxl-007 segedit validation findings

Severity 1 means an invalid input can produce wrong data silently or a damaged file can be accepted or written. Severity 2 means the input fails or affects validation state without demonstrated silent data corruption.

| Function | Synthetic input | Expected | Actual | Severity |
| --- | --- | --- | --- | --- |
| `SegPart.stored`, `SegPart.payload` | Offset -1, offsets past EOF including 2**32 and 2**63, negative length, or a length that overruns EOF | Diagnose the invalid range | A negative offset can read before the stream. Other invalid ranges can return empty or truncated bytes. | 1 |
| `SegPart.page_len`, `SegPart.page_cap` | Page -1, first nonexistent page, or page 9, 2**32, or 2**63 | Diagnose an invalid page index | Returns full-page or last-page dimensions for a nonexistent page. | 1 |
| `SegPart.member_raw`, `frame_before`, `frame_after`, `occurrences_in` | Member -1, alone for direct access or mixed with member 0 for scanning | Reject the negative member index | Python indexing selects the last member. The scanner also uses the negative index to derive a joined offset. | 1 |
| `Session.member_hs` | Member -1, first nonexistent member, or a larger invalid index | Diagnose an invalid member index | Returns the short or long header size from the index comparison alone. | 1 |
| `Session.touch` | Negative offset or length, EOF overrun, or large offset or length | Refuse without changing the dirty-member set | Silently accepts the range. Depending on the input it records a negative index, the EOF sentinel, or no member at all. | 2 |
| `Session.dirty_raws`, `build`, `write` | Offset -1 or old length -1 | Refuse before compression or output creation | `dirty_raws` selects the last member for the negative offset and applies Python slice semantics to reversed or negative spans. `build` and `write` proceed to compression with the resulting bytes. | 1 |
| `Session.dirty_raws`, `build`, `write` | Edit starts at or beyond EOF, including 2**32 and 2**63 | Diagnose an invalid edit offset before output creation | The member lookup returns an EOF sentinel and the next member-boundary lookup raises `IndexError`. | 2 |
| `Session.new_stream_pages` | Negative offsets or lengths, reversed overlapping patches, past-end patches, and both large integer boundaries | Diagnose invalid patches before yielding a page | Depending on the span, yields bytes from an invalid mapping, yields no pages, or hits an internal assertion instead of identifying the invalid patch. | 1 |
| `verify_output` | Page -1 or a positive nonexistent page, including 2**32 and 2**63 | Diagnose an invalid page before output readback | Page -1 aliases the last sector in the synthetic chain and reaches readback. Positive nonexistent pages fail through sector indexing or page calculations. | 2 |

The tests assert the observed EOF clipping and sentinel behavior of `Joined`, the documented single-partition shortcut, and acceptance of disjoint edits in reverse order. On 32-bit ID streams, negative IDs, 2**32, and 2**63 fail at `struct.pack`. The last two are representable on unsigned 64-bit streams, where the lookup returns no occurrences for the synthetic data.

The suite builds sector and gzip data from a fixed seed with structural fields packed explicitly. It exercises real segment parsing, byte access, scanning, edit validation and writer preflight. The synthetic stream uses a supplied sector map and an ECC boundary double. Product validator, decoder context and savegate boundaries are isolated. Direct parameter mutation and resolution cases require the missing `rvtballet.edit` module and skip in this checkout. Production compression, parity and full CFB save verification are outside the exercised paths.
