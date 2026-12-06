# cxl-041 stable.py documentation audit

The new probes use seeded synthetic payloads, in-memory CFB builders, fake
clocks and controlled I/O hooks. The existing stable tests provide the
baseline cases. The new tests add boundary, exception and race probes rather
than repeating those cases. Where current behavior differs from a claim,
the tests record it with a `# NOTE:` comment. Strict xfails assert the desired
behavior for reproduced defects.

## Reproduced defects

| Function | Claim or invariant | Synthetic input and expected behavior | Observed behavior | Severity |
| --- | --- | --- | --- | --- |
| `guard`, module docstring | A read never answers while a file is being saved. | Rewrite byte 65536 outside all sampled spans in a 1 MiB file during the guarded query while preserving size and mtime. Expect rejection. | Both fingerprints compare equal and the query returns the rewritten byte. | 1 |
| `snapshot`, module docstring | A full-copy comparison catches a same-size, same-mtime rewrite between sampled blocks. | Change one unsampled byte during copying and restore the source before its closing fingerprint. Expect rejection of the different copy. | Default mode reports stable and yields the different copy. `RVTBALLET_FULL_HASH=1` rejects both attempts in this scenario. | 1 |
| `run`, `FileChanged` | A detected change gives a diagnostic and no answer. | Have the query call `say` and then change sampled bytes. Expect exit 75 and no answer. | Exit 75 and a single diagnostic arrive after the answer has already been delivered. | 1 |
| `cfb_check` | Every used sector is inside the file. | Set the directory sector's FAT link to sector 200 in a 1536-byte CFB. Expect `Damaged`. | The check scans FAT entry indices for allocation and never validates this link target. It returns `None`. | 1 |
| `cfb_check` | The header and FAT get a structural sanity check. | Set the first directory sector field to ENDOFCHAIN. Expect `Damaged` because a directory start is required. | The reserved value bypasses the directory-start check and the file passes. | 1 |
| `cfb_check` | A truncated or half-written FAT structure is rejected. | Declare one DIFAT sector, put the FAT index only in the second sector of the chain, and expect `Damaged`. | The inclusive loop bound lets the second DIFAT sector supply the FAT and the file passes. | 1 |
| `fingerprint`, `sample_hash` | Full mode hashes the whole file and an unreadable file raises. | Report size 1536 and return EOF immediately after a 512-byte prefix. Expect an error instead of a fingerprint. | The fingerprint carries size 1536 and the digest of the 512-byte prefix. The default sampled path also incorporates short reads without checking lengths, as demonstrated by the existing truncation probe. | 1 |
| `wait_quiet` | The file's stat is identical across the settle interval. | Return the same size and mtime but different inode and device from the two stamps. Expect `InUse` with zero retries. | The second stamp is returned because only size and mtime are compared. | 2, a subsequent guard may fingerprint the replacement |

## Documentation differences and limits

| Function or location | Claim | Observed behavior or audit limit |
| --- | --- | --- |
| Module overview | Three read-only, cheap tools. | The overview lists five operations. Source access is read-only. Snapshot writes a private copy and the sweep can delete temporary directories. Snapshot cost scales with file size. |
| Module overview | See `docs/stable-read.md`. | The referenced file is absent from this checkout. |
| Module overview, `fingerprint` | A stat and about 100 KB of reads, independent of size. | The stat is on the open handle. Under default settings, files through 192 KiB get one whole-file read. Larger files request 192 KiB across 18 reads, with possible overlap. Full mode scales with file size. |
| `_offsets` | Samples consist of a head, a tail and 16 evenly spaced blocks. | Small files have one whole-file span. Large files return the head and tail first, then 16 interior starts on a spacing grid plus deterministic jitter under 4096 bytes. Adjacent gaps differ and spans can overlap. |
| `fingerprint` | Read failure raises a FileChanged-style OSError. | Explicit read errors propagate unchanged, such as the injected EIO. `_Guard.verify` is the layer that converts a failed closing fingerprint to `FileChanged`. |
| `side_files` | Recent Revit backup/temp examples include four-digit RVT backups and `*.tmp`. | Matching uses a basename or stem prefix with suffix and digit heuristics. A different extension and extra digits can match. An unrelated `.tmp` is skipped. Results are sorted. The age window is inclusive from -60 seconds through `within`, so some future mtimes qualify. |
| `side_files`, `_SIDE_SUFFIX` | The hidden suffix is Savegate's atomic-write temp and the name is `.<name>.<hash>.<rand>.sgtmp`. | A synthetic name of that shape matches, as does a stem-prefixed `.sgtmp` with no hash or random component. The visible caller in `segedit.py` requests the suffix, but the external Savegate prefix implementation and actual writer naming cannot be verified here. |
| `side_files` | Revit writes these files and a share can hide them. | Synthetic names and the directory/stat failure paths test the observer. Actual Revit writer conventions and share visibility cannot be verified with synthetic-only inputs. An absent name provides no evidence about whether the share hid it. |
| `wait_quiet` | An identical stat is observed across `settle` seconds, with doubling backoff and a retry budget. | An old, non-skewed file gets two stamps without a settle sleep, as the inline comment says. Exactly -300 seconds still counts as recent and a larger future skew triggers the settle check. The check compares size and mtime only. Positive quiet backoff caps at 30 seconds. Zero quiet uses fixed backoff and skips age and side-file rejection. The budget permits the initial attempt plus `retries`. With quiet enabled, the side-file window is the greater of quiet and 30 seconds. |
| `wait_quiet` | A very future mtime indicates share clock skew, and the guard fingerprint covers a silent writer for an old file. | The -300-second threshold is a heuristic and the underlying cause cannot be inferred from stamps. The settle check still runs for the skew case. A silent writer is only covered if a compared field changes, as shown by the unsampled guard rewrite. |
| Module overview | Revit, copying, syncing and 9p can produce mixed-version reads. Filesystem precision controls timestamp exactness. | Hooked writes reproduce the underlying race. Writer-specific behavior and hardware or filesystem precision are outside the synthetic audit. |
| `_zero_blocks` | Rejects an all-zero tail or two all-zero spread blocks of at least 4 KB. | Entirely skipped through 192 KiB. Above the cutoff it checks a 64 KiB tail and the final 4 KiB separately, ignores the head and tolerates one zero spread block. The bypass is applied by `cfb_check` only for the exact environment value `1`. |
| `_zero_blocks` | Preallocation or interrupted copying explains zeros that FAT cannot show, and 1080 samples of 60 real projects had no zero blocks. | Synthetic bytes show that FAT can pass with a zero payload region. The bytes have no provenance signal, so the cause and historical corpus count cannot be verified. |
| `cfb_check` | Returns `None` or raises `Damaged`. | Structural rejections raise `Damaged`. Injected header EIO escapes unchanged. The reverse FAT scan finds the highest non-FREE entry index, which is different from validating sector references. |
| `guard` | A changed entry fingerprint causes a closing error, and body errors on changed files are replaced. | Ordinary body errors are chained to `FileChanged` when a change is detected. `KeyboardInterrupt`, `SystemExit` and an existing `FileChanged` bypass the closing comparison. The exact disable switch bypasses all work. Fingerprint comparison ignores inode/device differences when either value is zero. |
| `guard` | A parse error during a torn read is caused by the change. | The wrapper can establish that a body exception and a fingerprint change co-occurred. It cannot establish that the write caused the exception. |
| `snapshot` | A file-sized amount of disk space is needed. | The preflight requires file size plus 64 MiB. One byte below that threshold fails before a temporary directory is created. Exact equality proceeds, with mode 0700 on the directory. |
| `snapshot` | The source fingerprint is identical before and after copying, and the copy is deleted on exit. | Source equality is defined by `Fingerprint.diff`, which can ignore unknown inode or device. Cleanup is attempted on normal and exceptional exits, using `ignore_errors=True`. Removal in the presence of filesystem errors is therefore best effort. |
| `sweep_stale_snapshots` | Old per-user directories hold full copies left by killed processes. | The sweep checks prefix, directory type, UID and strictly greater age. An old directory with a 16-byte payload is removed regardless of origin, contents or process liveness. The historical SIGKILL or power-loss explanation cannot be verified from those fields. |
| `run` | Every RVT, RTE or RFA path is guarded, and quiet defaults to five seconds with zero meaning off. | Detection is case-insensitive, also includes RFT and requires an existing regular file. Nested or disabled runs bypass wrapping. The default is environment-configurable, zero retains settle and fingerprint checks, and a lone `--quiet-secs` is forwarded. |
| `run` exception comment | FileNotFoundError and PermissionError imply a file vanished or became unreadable during save/replace. | Within the guarded dispatch boundary, those exceptions map to exit 75 even when raised by the callback without a save. When there are no guarded arguments, the handler is bypassed. The diagnostic cannot establish the cause. |
| `ENV_OFF` comment and `run` docstring | The disable switch is for raw-reader tests, and the wrapper is used by the read-only commands. | Exact value `1` disables wrapping for any caller, including ordinary queries. The checkout has wrapper call sites in `fastquery.py`, `infocli.py` and `cli.py`. A universal claim about all readers or all uses of the environment variable cannot be established by synthetic module tests. |
| Module overview | The guard is cheap. | Read counts and byte budgets are reproducible. The qualitative performance claim has no threshold, and runtime depends on filesystem and mode. |

## Direct coverage inventory

The following functions or methods had no direct invocation in the existing
tests. Some were reached indirectly and some were replaced by test doubles.

| Function or method | New direct probe |
| --- | --- |
| `_zero_blocks` | `test_zero_regions` calls it directly for full tail, final block, spread count, head, short region and small-size cases. The nested predicate is exercised through these calls. |
| `_Guard.__init__`, `_Guard.verify` | `test_guard_verify_reports_disappearing_source` constructs the verifier, checks a stable fingerprint and then verifies a removed source. |
| `sweep_stale_snapshots` | `test_sweep_respects_age_owner_and_entry_type` checks the default base and age, missing base, strict age cutoff, foreign owner, ordinary names, file and symlink exclusions, and an entry vanishing during inspection. |

The remaining direct entry points already appear in the existing tests,
including construction of `FileChanged`, `InUse` and `Damaged`. The audit
also checks their shared diagnostic, path and reason contract.
`test_q11_stable_fingerprint.py` covers offsets, sampled hashing, stamps,
fingerprint fields/diffs, passed-in descriptors and side-file discovery.
`test_q11_stable_wait.py` covers both environment switches, age/backoff,
quiet=0, context/decorator behavior and ordinary error replacement.
`test_q11_stable_snapshot.py` covers core CFB header/FAT failures, capacity,
copy boundaries, retries and cleanup. `test_q11_stable_run.py` covers callback
return values, diagnostics and dispatch. Some existing tests assert desired
behavior that differs from the implementation. Verification for this audit
is the requested standalone file.
