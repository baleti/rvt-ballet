# cxl-044 rvtfile docstring and comment audit

The tests use seeded synthetic payloads and in-memory stream containers. They replace the OLE reader, decoder, allocator, platform module and index backend at their interfaces. No project files are opened or written.

## False, stale or untestable claims

| Function or scope | Claim | Observed behavior |
| --- | --- | --- |
| Module | Shared by the query engine, CLI and edit tools. | `fastquery` and `infocli` reference these helpers. The checked-in edit implementation in `segedit.py` has its own path helper and does not import `rvtfile`. Use by external edit tools cannot be verified in this checkout. |
| Module | The helpers moved from `fastinfo.py` when its scan was replaced on 2026-11-14. | The compatibility shim re-exports the same helpers and its scan wrapper delegates to `fastquery.scan`. The checkout starts after the move, so it cannot independently establish the historical date or sequence. |
| `_tune` | The Rust decoder uses one thread. | The helper defaults `RVT_THREADS` to `1` and preserves an existing value such as `4`. Actual native thread counts are outside this synthetic test. |
| `_tune` | One malloc arena, with `-8` identified as `M_ARENA_MAX`. | The helper requests glibc's arena limit with `mallopt(-8, 1)`. Library or symbol lookup can fail silently, and the return code is ignored. The test verifies the call, not native allocator behavior or the platform constant on other libraries. |
| `_tune` | Peak memory fell from 1.9 GB to 0.43 GB on a 15 MB file with 17k ElementHeaders containing 60 KB trees. | Historical corpus sizes and measurements cannot be verified under the synthetic-only constraint. |
| `_paths` | Importing `plat` adds sibling `rvt-core` and `rvt-sheets` directories. | `plat.py` is absent in this checkout. The test shows that the helper imports a stand-in after adding its own paths, retains its side effects and proceeds when the import fails. Actual sibling discovery depends on the missing module. `noqa: F401` is a lint directive for the side-effect import. |
| `saves` | A record has four zero bytes after the name and a zero u32 after its two IDs. | The parser checks the available length and reads the timestamp 16 bytes after the name. Neither zero word nor the intervening IDs are inspected. The two zero-word defects are isolated below. |
| `saves` | The record contains the user name as UTF-16. | Only runs of at least three printable ASCII code units match. A valid name with a non-ASCII prefix and an ASCII suffix is silently shortened to its suffix. A name without a qualifying run cannot match. |
| `saves` | Unix seconds were verified against the mtimes of four seed files. | Synthetic tests exercise little-endian seconds and the existing tests pin the strict interval `1,000,000,000 < timestamp < 2,200,000,000`. The historical mtime comparison is unavailable. |
| `_reduce` | Keeps only fields the lists need, including for DBView/ViewSchedule records. | The reducer applies static field lists, with nested projections for Level and CategoryElem. The schedule class it accepts is `DBViewSchedule`. Literal `ViewSchedule` is a query alias and yields no retained fields. Field selection can be verified synthetically. Whether every retained field is required by all list consumers is not established by this helper. |
| `_reduce` | DBView/ViewSchedule records are large trees and full records accounted for about 250 MB of baseline RSS on a 900 MB file. | A synthetic extra tree is discarded. Actual record sizes and the historical RSS measurement require the original decoder and corpus. |
| `file_info` | Runs in "seconds." | No duration bound or measurement conditions are specified. The synthetic test verifies the metadata, partition count without stream opens, and save-time formatting. It cannot establish project-file latency. |
| `elements_from_index` | Reads the persistent index in about 20 ms once built. | The adapter calls the loader and returns its arrays without copying or directly invoking a scan. Persistence, elapsed time and any internal scans by the backend cannot be verified because `elemindex.py` is absent. |
| `elements_from_index` | Returns the listed keys or `None` when no current index exists and building is disabled. | The listed keys omit `cat_resolved`, which is always present on success and is `None` for a legacy result without that field. Loader misses reported as `FileNotFoundError` or `OSError` return `None` by default. An unavailable backend raises `ImportError` before that handler. |
| `elements_from_index` | Cache freshness is keyed by path, size, mtime, inode and ctime. | The wrapper passes only the path to `load` and delegates freshness entirely. The stand-in covers the stale result path. The five-field cache key cannot be verified without the backend. |
| `elements_from_index` | Raw categories reflect ElementHeader IDs, positive IDs are CategoryElem IDs, and resolved categories agree with scan for indexes built after 2026-11-14. | The wrapper forwards both columns verbatim. The synthetic example covers a positive CategoryElem ID, a negative builtin ID and the raw/resolved missing sentinels. A separate test compares against the resolver used by scan when NumPy is available. Provenance from actual headers, the date cutoff and equivalence of the backend's resolution cannot be verified here. |

## Strict expected failures

| Function | Synthetic input | Expected | Actual | Severity |
| --- | --- | --- | --- | --- |
| `saves` | ASCII user, nonzero first word, ordinary IDs, zero padding and plausible time | Reject the malformed record | Returns the user and timestamp as a valid save | 1 |
| `saves` | ASCII user, zero first word, ordinary IDs, nonzero padding and plausible time | Reject the malformed record | Returns the user and timestamp as a valid save | 1 |
| `saves` | UTF-16LE username starting with U+00E9 followed by eight ASCII letters and a valid suffix | Return the complete username and time | Returns only the eight ASCII letters and the correct time | 1 |

## Direct coverage before this audit

- No direct tests for `_tune`, `_rss_mb`, `_trim`, `_paths`, `file_info` or `elements_from_index`. The CLI tests substitute `file_info`. The new tests call all six directly.
- Existing direct tests cover `basic_info`, `project_information`, `saves`, `editors`, `_reduce`, `_sc` and `_plausible`. The audit relies on their existing parser, timestamp-boundary, signed-ID and nested-projection cases and adds the missing layout, reducer and integration cases.
