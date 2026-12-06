# stable.py error paths

All explicit raises and except clauses in the public functions were reached
across the new tests and the existing synthetic tests. The new tests also
reach the three zero-region checks used by `cfb_check` and both error paths in
the closing guard verifier.

| Function | Cases exercised | Coverage |
| --- | --- | --- |
| `quiet_default` | Invalid environment value falls back to the default | Existing wait tests |
| `side_files` | Directory listing denied and candidate stat fails | Existing fingerprint tests |
| `wait_quiet` | First and second stat failures and a fresh side file exhausts the budget | New tests |
| `wait_quiet` | Recent mtime and changing size or mtime exhaust the budget | Existing wait tests |
| `cfb_check` | Empty file, invalid signature or shift, incomplete FAT list, sector extends past EOF, empty FAT, directory outside FAT | Existing snapshot tests |
| `cfb_check` | Short DIFAT or FAT, free directory slot or short directory lookup, all three zero-region checks | New tests |
| `guard` | Immediate re-raise of interrupt, exit or existing FileChanged, ordinary body error after successful verification, fingerprint difference | Existing wait tests |
| `guard` | Closing fingerprint I/O failure on normal exit and replacement of an ordinary body exception with a chained FileChanged | New tests |
| `sweep_stale_snapshots` | Directory listing and entry lookup denied | New tests |
| `snapshot` | Insufficient reserve, retries exhausted on destination mismatch, Damaged re-raised by validation, interrupt after copy | New tests |
| `run` | Both invalid quiet option forms, both open-race exceptions on an existing .rvt path, Damaged from snapshot validation | New tests |
| `run` | Status 75 for InUse and FileChanged from the real guard | New tests |

No explicit raise or except remains unreachable. `enabled`, `sample_hash`,
`fingerprint` and `path_stamp` have no explicit raises or handlers. The new
tests also exercise propagated read failures in both hash modes.

The new cases check the source bytes, mtime, inode, device and mode, and check
for extra entries in the temporary directory. The existing tests listed
above supply cases that would otherwise be duplicated. atime can change
through ordinary reads.

## Defects reproduced

- **Severity 1.** `cfb_check` accepts a compound file whose first directory
  sector is ENDOFCHAIN or FREESECT, even though the FAT and file length are
  otherwise consistent. Both values should raise Damaged because neither
  identifies the mandatory directory sector. The function returns None.
- **Severity 1.** `snapshot` writes 17 bytes of a copy, receives an OSError,
  and then receives PermissionError while unlinking the partial destination.
  The caller should see no partial copy left behind. The original OSError
  propagates while the truncated copy remains on disk and the cleanup failure
  goes unreported. The test removes the residue after restoring unlink.

## Suppressed errors

- No bare except clauses. `guard` catches BaseException and propagates it or
  replaces it with a chained FileChanged when verification detects a problem.
- `side_files` treats a failed listing as an empty result and skips candidates
  whose stat fails. A denied listing or stat can hide an active save marker
  from `wait_quiet`.
- `sweep_stale_snapshots` returns on listing failure and skips entry lookup
  errors. Its recursive removal and both of `snapshot`'s cleanup paths pass
  `ignore_errors=True`, so stale or partial copies can remain silently.
- `quiet_default` silently substitutes the default for an invalid numeric
  setting. This affects timing. `run` converts its handled errors into
  diagnostics and exit statuses.
