# cxl-279-infocli-boundary

## Confirmed findings

| Severity | Function and input | Expected | Actual |
| --- | --- | --- | --- |
| 1 | `_ops` through `_same`, with a decoded integer of `2**31`, `2**32`, or `2**63` and a requested new value one larger | A request for an exact integer field value rejects the adjacent integer. | The comparison accepts the wrong value and reports no unmatched changes. The relative tolerance already exceeds one at the first two values, and conversion to binary64 also collapses adjacent integers at `2**63`. |
| 1 | `_allrec` and `_walk`, with one string field whose 12,000-character prefix is identical and whose suffix changes | The record reports one changed field. | The flattened representations share their first 12,000 characters, so the record reports zero changed fields and an empty change map. The field values are silently lost from the comparison. |
| 1 | `_diff --all-records --ops`, with an empty operation list, equal header summaries, and one full record present on either side only | The extra or missing record is unexpected and the command exits 1. | The report shows `only_a` or `only_b` equal to 1, but `unexpected` stays zero and the command exits 0. |

The reproductions use strict expected failures. Injected `struct.error`, `OverflowError`, and `MemoryError` produced single-line diagnostics and exit 1 at the public entry point. The injected file-change exception produced exit 75.

## Boundary inventory

| Area | Runtime boundaries exercised |
| --- | --- |
| Size gates | Decimal MB (1,000,000 bytes), default 150 MB for check and 120 MB for full-record diff and grouped counts. Both diff operands, equality at the cap, configured caps, and reported sizes through `2**63`. |
| Memory cap | Default 0.9 GB, 3.5 GB set by full-read commands, caller override, numeric forwarding and the nonempty child/bypass switches with child marker `1`. |
| Cache | Full-width size in the key, source digest prefix of 8 hex characters, key prefix of 16, 5-character JSON extension replacement, decimal PID in temporary names, refresh and cache-hit paths. `fq1` is a version string. |
| Flattening and comparison | 60 default output entries, 64 sequence items, 12,000 characters per representation, 100,000 and `10**6` field budgets, and 40/20 entries in deep/all-record displays. Operation truncation compares the total changed count to the displayed count. |
| IDs and tolerance | Eight-byte signed decode, signed 32-bit plausibility limits with named exceptions, `-1`/missing and `0` labels, arbitrary Python integer IDs in diff, and the inclusive `1e-9 * max(1.0, abs(x))` comparison. The binary64 cutoff uses adjacent representable values. |
| CLI output | Editor/change/problem previews of 12/8/30, one-decimal MB and JSON time, integer text time, three-decimal feet/metres with a 0.3048 conversion factor, JSON indent of 1, and the fallback `--limit` integer parser around its zero default. The diagnostic selects an input name once there are two argv entries. |

List lengths that would require multi-gigabyte allocations are exercised via reported sizes or virtual output lengths. Positional indexes, formatting widths, return codes and literal fragments are configuration or output contracts. The module has no local page/sector size, floor division, struct format or binary unpack; the page ECC, gzip and container checks are delegated to Save Gate. This source-only checkout lacks the platform/reader modules and the native decoder is stubbed. Real memory-cap enforcement, binary decoding and page/sector validation remain outside this sweep.
