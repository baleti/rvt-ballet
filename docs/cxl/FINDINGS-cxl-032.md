# cxl-032 segedit docstring and comment audit

Scope is `rvtballet/segedit.py`. Tests use seeded synthetic payloads, in-memory
sector and member layouts, and ordinary temporary byte blobs for file operations.
Fixed markers, little-endian fields, checksums, and encoded text are derived
from the synthetic inputs or imposed by the format. Dependency doubles test
calls and data at the integration boundaries. The verifier uses NumPy when
available via `pytest.importorskip`.

## Confirmed bugs with strict expected failures

| Function | Synthetic input | Expected | Actual | Severity |
| --- | --- | --- | --- | --- |
| `Session.new_stream_pages` | Empty patch list with delta 0, as produced by an empty edit or fit filtering out unchanged members | Yield no pages | Indexes `patches[0]` and raises `IndexError` | 2 (save fails) |
| `Session.new_stream_pages` | One byte of growth on page 0 and one byte of shrink on page 2 | Rewrite all three pages because the offset shifts through page 1 | Yields pages 0 and 2 only. Page 1 retains bytes at the old offsets | 1 (can write damaged data with verification disabled) |
| `_pwrite_stream` | A write of eight bytes where the underlying write returns three | Complete the write or signal failure | Reports eight bytes written and leaves five old bytes behind | 1 (can silently write damaged data) |
| `verify_output` | An intended 90-degree rotation with decoded direction still equal to the original, isolated at the readback layer | Refuse the semantic mismatch | Returns the old direction in a successful verification report | 1 (wrong decoded result accepted silently) |
| `verify_output`, `_check_page_bytes` | Dirty first member with correct compressed bytes and matching length footer, but X2 set to 4294967295 | Refuse inconsistent frame fields | Allows the dirty frame bytes and never compares X2 with the intended field | 1 (damaged output accepted) |
| `Session._frame_fields` | A 40-byte member, X1=1 and X2=24, with a first record link of 1000 and an equal-size replacement | Refuse the invalid record chain | Returns (1, 24) because the X2 arithmetic passes and the writer skips the chain walk | 1 (damaged input accepted) |
| `group_and_option` | A group tag in a candidate with a known ID, a decoder exception, and an otherwise readable target | Refuse when group membership cannot be established | Swallows the decoder exception and returns no membership | 1 (potentially wrong membership returned silently) |

## False, stale, or qualified claims

| Function or comment | Claim | Observed behavior |
| --- | --- | --- |
| Module introduction, `SegPart.__init__`, `_walk`, `Ctx.__init__` | Reads only directory/FAT, 24-byte headers, and ISIZE trailers | The member walk avoids inflation, but first reads a payload probe of up to 4096 bytes, reads 34-byte header windows including gzip bytes, and reads 16 bytes covering trailer and footer. Model context also opens and inflates `Formats/Latest` and attempts an ES schema load. |
| `SegPart._walk`, `frame_before` | First run matches the old walk exactly, with a 44-byte partition head | The normal fixture uses 44 bytes and 32-byte inter-member distances. The reader derives `st0` from the first exact gzip marker within its 4096-byte probe, and `frame_before(0)` returns all bytes preceding it. A later run after a raw interlude is skipped. Exact old-writer equivalence is external. |
| Module scan description, `Joined`, `occurrences_in` | Constant memory and an LRU of inflated members | The inflated-member cache is bounded but evicts by insertion order because hits do not promote. The scan retains edge bytes per member, occurrence lists, and worker results, so total scan memory can grow. The existing `test_cache_promotes_hit` already probes the LRU discrepancy. |
| `occurrences`, `occurrences_in`, boundary comment | Every pattern, including cross-boundary matches. Comment says last and first 15 bytes | Workers retain 16 bytes per edge and the merger requests up to `len(pattern) - 1` from each of two adjacent members. Existing boundary regressions expose wrong offsets for short left tails and missed matches across three members, across an empty member, and for a split longer than the edge buffer. These are severity 1 wrong results. The new scanner cases cover edge storage and the large-scan pool threshold without repeating those existing regressions. |
| `Session.__init__` expectation tuple comment | `(eid, kind, check fn on the new record bytes)` | Expectations are four items, with kind-specific arguments and expected values or original templates. |
| `Session._legacy_check` | Header size always measured by rounding `(ISIZE-X2)/X1` | Zero X1 uses `12+W` directly and can establish the first record member. `member_hs` uses only that first-member boundary and does not return the original per-member measurements. |
| `Session._modify` and module refusal list | Edits crossing a member boundary are refused | A single patch that crosses is refused. A record can span members and still be modified when its size stays fixed and its individual patches fit. The next-A member is marked touched even if next-A stays unchanged. Short records update the stamp and next-A without a long record length field. |
| `Session._frame_fields`, module refusal list | Refuses frames whose stored X1/X2 disagree with the record chain | Checks the X2 arithmetic for each dirty member. It walks the original and replacement record chains only when raw length changes. The size limit admits an originally oversized member at its original size. When the maximum original ISIZE exceeds 131088, that maximum becomes the general limit. |
| `Session.build`, `FIT_YEARS`, module fit description | Auto tries fit before shift, and fit leaves frames untouched. Module names 2020/2024/2026 | Auto selects shift immediately when version is missing or outside 2024-2026. Explicit fit is refused in 2020. Fit preserves compressed size, but changes X2 when raw size changes. Untouched members are omitted from fit patches, although the build report lists all the initially dirty members. |
| `Session.new_stream_pages`, module layout description | Yields differing pages, all later pages in shift, and only touched pages in fit | Selection depends on net delta. Nonzero delta yields pages from the first patch through the end. Zero delta selects patch pages even for shift, and yields a patched page even if its bytes are identical. See the expected failures for empty and balanced patches. |
| `Session.write`, `Refused`, module verification description | Destination must not exist, verification precedes rename, and refusals mean nothing was written | The existing-destination check precedes staging. Verification precedes rename by default and is optional via `verify=False`. A verification refusal removes the staged copy. In-place post-commit mismatch can raise `Refused` after a commit attempt and recovery, so the exception docstring is too broad. |
| `verify_output`, declared-spans comment | Validates all untouched compressed members and all changes against declared spans | Equal-length untouched members are individually compared only when touched, when their start page is selected, or when their relative displacement is unexpected. Page and sector comparisons supply additional coverage. The independent span loop checks only equal-length members below 300000 bytes. Size-changing spans rely on the dirty builder. |
| `verify_output`, occurrence reuse comment | Reuses untouched occurrences and scans only dirty members | The rescan includes the existing immediate neighbors of every dirty member. It excludes retained source hits in dirty members, hits after a dirty member, and hits whose end falls in a dirty member. |
| `verify_output`, module verification description | Frames are consistent and all edits read back with their expected values | The walk checks segment stored lengths and member count. Dirty X2 can bypass validation, and rotate reports a direction without checking the requested change. Text, numeric, and move readback reject the mismatches exercised here. |
| `_check_page_bytes` | An untouched member starting on an earlier page can escape detection | The dated fault-injection result is historical. The current helper refuses a synthetic continuation-byte corruption on the rewritten page. The exact historical 9-of-300 result is unavailable. |
| `apply_ops` | Documents strings, moves, and rotations | The accepted dispatch also includes validated `set_num` with Double or Int. Move defaults omitted `dz` to zero. |
| `group_and_option` | Finds group tags in one parallel pass, refuses unreadable data, and accepts real design option IDs | One occurrence scan uses serial execution for small inputs by default. Candidate decode exceptions are skipped. Option extraction uses digit runs below 2**31 and does not verify that an option record exists. |
| `save_in_place` | Move and rotate in place are refused | They can commit after the whole-model dependents check when it reports no risk. An explicit environment flag bypasses that check. The size threshold shifts by 20 bits, so the default labeled 150 MB is 150 MiB. |
| `save_in_place`, source-gate comment | Source validation is once per content and verified output is clean by construction | Cache keys are SHA-256, but the full-source switch bypasses the cache. The output gets a clean marker after commit and hash comparison. This records the writer's verification result, which has the coverage gaps above. |

## Claims requiring external evidence

| Function or comment | Claim | Observation available in this checkout |
| --- | --- | --- |
| Module introduction | Historic runtime, RSS, OOM, changed-member counts, one to three members, and 1008 of 1011 identical | Synthetic runs check byte locality and dirty-member handling. The historic inputs, measurement setup, and output files are unavailable under the synthetic-only scope. The implementation imposes no three-member dirty limit. |
| Module introduction, `product_save` | No product caller yet, and the hook matches product behavior and result shape | This checkout contains the gated hook and no product save call site. Tests check branch routing, fingerprint forwarding, gate calls, fallback, result fields, and overwrite cleanup. Actual integration and `save.result_json` parity require the absent product implementation. |
| `_walk`, `trace`, `template`, `_spans`, `_modify`, `_apply_geom`, `_frame_fields`, `partition_of` | Equivalence to rvtw, wlrec, Gen, Editor, wlpart, or old product semantics | Tests check the local offsets, ordering, candidate selection, duplicate rule, stamp/length updates, and partition refusals. Differential execution requires the absent old implementations and Revit schema data. The assertion that Revit may choose an unedited cross-partition duplicate is external. |
| `_legacy_check`, module refusal list | Legacy layout corresponds specifically to 2017/2018 files | Synthetic frame ratios exercise the refusal. Attribution to actual Revit years requires real files. |
| `known_ids`, `set_string_pid`, `set_num`, `_validated`, `_guards_geom`, `move`, `rotate` | Product element ID, text/enum/derived/numeric rules, verified classes, and unchanged geometry transform semantics | Tests check delegation, the local trace/guard decisions, and the resulting byte encodings. The external validator, class allowlist, transforms, genlib rekey/restamp, and element index are absent. |
| Module layout text, `Session.build`, `new_stream_pages`, `verify_output`, `FIT_YEARS` | Shift uses level 9 and is byte-identical to the old writer. Fit inserts empty stored blocks and is Revit-compatible. Pages carry correct Revit ECC | Real gzip CRC/ISIZE and patch accounting are exercised. Compression budget and ECC calls use doubles. The actual compressor, ECC implementation, historical equivalence runs, and VM opens are external. The file-size independence claim applies to the patch writes, not to clone fallback or full-file verification. |
| `clone_file` | Kernel CoW clone and kernel-side range copy, with fallback for unsupported cases | Tests exercise control flow, partial-copy offsets, reset, and exact final bytes by injecting the syscall outcomes. Actual CoW allocation and filesystem behavior depend on the host. |
| `file_version`, `group_and_option`, `save_in_place` | Version key, membership parity, physical gate file (`SAVEGATE_GATE`), hash-verified backup, atomic commit, and product dependency rules | UTF-16 parsing, group fields, gate arguments, backup fingerprint, staging order, rename, and post-commit checking are exercised. Real savegate gate parsing, backup and lock semantics, plus product membership extraction, require the absent dependencies. |

## Functions without direct tests before this audit

The existing segedit tests are `test_q10_seg_joined.py` and
`test_q10_seg_validate.py`. They already directly exercise the Joined API,
`occurrences`, `occurrences_in`, `_validated`, `_apply`, and the missing-source
path of `apply_ops`. They inspect the signatures of `file_version` and
`worksharing` only. `_scan_worker` ran indirectly through the scanner.

New coverage by area:

- Container and context: `_paths`, `SegPart.__init__`, `meta`, `light`,
  `stored`, `payload`, `page_len`, `page_cap`, `npages`, `_walk`,
  `member_raw`, `frame_before`, `frame_after`, `_scan_worker`, and
  `Ctx.__init__`.
- Session and records: `Session.__init__`, `year`, `fit_allowed`,
  `_legacy_check`, `known_ids`, `member_hs`, `ids_occ`, `_decode`,
  `trace`, `template`, `_replace`, `touch`, `_spans`, `_modify`,
  `set_string_pid`, `set_num`, `resolve_pid`, `_guards_geom`,
  `_apply_geom`, `move`, and `rotate`. The geometry entry points exercise
  `_fake_edit` with the real adapter construction.
- Writer and verifier: `dirty_raws`, `_frame_fields`, `build`,
  `new_stream_pages`, `write`, `_pwrite_stream`, `clone_file`,
  `verify_output`, and `_check_page_bytes`. Nested helpers are exercised
  through their enclosing functions.
- Integration: `partition_of`, `_savegate`, `file_version`, `worksharing`,
  `_sha256_file`, `group_and_option`, `_clean_dir`, `clean_known`,
  `clean_mark`, `save_in_place`, `product_save`, and `main`. The audit also
  covers successful `apply_ops` dispatch and reporting.

Verification command:

```sh
python3 -m pytest -q -p no:cacheprovider tests/test_cxl_032_segedit_docaudit.py
```
