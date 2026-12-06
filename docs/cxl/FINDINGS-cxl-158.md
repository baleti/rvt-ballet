# cxl-158 segedit scaling

The tests use seeded in-memory streams with 1 KiB random gzip members for
the reader and build stages and 64,896-byte payload pages for page assembly
and verification. They exercise real member walking, inflation, scanning,
edit staging, frame and patch generation, page assembly and page byte
comparison. The sector reader uses an in-memory backing buffer. Shift
compression uses stdlib zlib at the writer's encoder boundary, and the page
encoder returns the assembled payload. End-to-end `apply_ops`,
`save_in_place`, and `verify_output`, fit encoding, actual ECC, and the
multiprocessing scanner are outside this benchmark. The source checkout
lacks the companion decoder, encoder, and save integration.

Each time in the table is the minimum of three `perf_counter` measurements
in milliseconds. A separate `tracemalloc` run measures peak allocated
bytes. Fixture construction and result checks are outside both
measurements. Peak/input is the largest observed ratio across the four
sizes. The cap rounds up three times that ratio and is fixed in the test
so an allocation regression cannot raise its own limit. Input bytes are
raw member bytes for the member stages (plus the 16-byte needles in the
growing-pattern test) or payload bytes for the page stages.

| Operation and workload | n | n ms | 2n ms | 4n ms | 8n ms | 8n/n | Peak/input | Cap |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `SegPart._walk`, member count | 128 | 0.273 | 0.535 | 2.029 | 2.286 | 8.38 | 0.187 | 0.6 |
| `Joined.get`, cold full read | 128 | 0.489 | 0.894 | 1.954 | 3.682 | 7.53 | 2.687 | 8.1 |
| `occurrences`, one needle, serial | 128 | 0.465 | 0.902 | 1.871 | 3.916 | 8.43 | 0.734 | 2.3 |
| `Session.dirty_raws`, one edit per member | 128 | 0.535 | 1.037 | 2.243 | 4.388 | 8.21 | 2.794 | 8.5 |
| `Session.build`, one dirty member, shift | 128 | 0.0535 | 0.0511 | 0.0601 | 0.0727 | 1.36 | 2.325 | 7.0 |
| `Session.new_stream_pages`, one deletion, all pages shift | 32 | 0.281 | 0.616 | 1.378 | 2.767 | 9.85 | 1.037 | 3.2 |
| `_check_page_bytes`, all pages compared, empty dirty set | 32 | 0.254 | 0.440 | 1.313 | 2.367 | 9.32 | 0.095 | 0.3 |
| `Session.new_stream_pages`, one patch per page | 64 | 1.924 | 6.057 | 22.972 | 100.162 | 52.05 | 1.020 | 3.1 |
| `occurrences`, one distinct needle per member, serial | 64 | 2.123 | 7.813 | 30.567 | 124.003 | 58.40 | 1.374 | 4.2 |

## Quadratic workloads

- `Session.new_stream_pages` rebuilds the segment map and scans every
  entry for each emitted page. One same-length patch per page grows
  both counts together, producing quadratic work.
- `occurrences` searches each member for every needle and revisits
  each boundary for every needle. With one distinct fixed-length needle
  per fixed-size member, both dimensions grow together even when each
  needle yields only one hit.

Both measured cases exceed the 20x time limit and satisfy their memory
limits. The time regressions are strict expected failures.

Additional quadratic paths identified by inspection are `Session.build`
with a growing fraction of dirty members (`_frame_fields` scans all
member sizes on each dirty member), and `_check_page_bytes` with a growing
number of checked pages and a dirty member on each page (each page
filters the full allowed-range list and each kept span scans the dirty
member growth list). In `verify_output`, the declared-span check can
also do quadratic work when many scattered one-byte edits produce one
changed byte each. It searches the full list of allowed spans for
each changed byte in same-length members under 300,000 bytes.
`verify_output` also tests membership in the supplied page list for
untouched, unscanned members. Sparse dirty members that shift a long
suffix can make both the page list and the number of those lookups grow
with input size, giving quadratic list-search work. These shapes have
no timing measurements in the table.

## Correctness finding

**Severity 1, damaged stream accepted.** `SegPart._walk` receives two
consecutive valid gzip members with a zero stored-length field in the
second segment's leading frame. The gzip signature and footer still
identify the second member. Expected `Refused` for the impossible
length. Actual behavior returns a successful member table containing
only the first member, silently omitting the second. The regression
test is a strict expected failure.
