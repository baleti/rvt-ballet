# cxl-040 stable read findings

| Function and synthetic input | Expected behavior and current result | Severity |
| --- | --- | --- |
| `cfb_check`, version 3 container with valid FAT entries and a directory start of `0xFFFFFFFE` (end of chain) | A compound file requires a directory start sector. Expected `Damaged`. The special value bypasses the directory check and the function returns `None`. A strict xfail records the defect. | 1, damaged file accepted |
| `sample_hash`, full hashing with 31 bytes available and `size=12` | A hash bounded by the supplied size would cover the first 12 bytes. The function requests an 8 MiB read and hashes all 31 bytes returned. A strict xfail covers a file with additional bytes beyond the stamped size. | 1, wrong digest returned silently |
| `fingerprint`, supplied descriptor whose stat fails with `EBADF` | The docstring describes a FileChanged-style read error. The original `OSError` propagates with its original message. | Error diagnostic |
| `side_files`, fresh directories named `model_backup`, `.model.rvt.token.sgtmp`, `Model_backup` or `model.1234extra.txt` beside `model.rvt` | The docstring describes nearby files and four-digit Revit backups. Matching directories count, and the digit rule accepts any suffix after four digits. The initial stem check is case-sensitive, so `Model_backup` is ignored. A matching unrelated directory can delay a read. | False positive and naming edge case |
| `quiet_default`, `RVTBALLET_QUIET=nan` | A finite value would allow a meaningful age comparison. The function returns a float NaN without validation. | Configuration edge case |
| `snapshot`, available space exactly equal to source size plus 64 MiB | The docstring describes a file-size space requirement. The implementation reserves another 64 MiB. Equality passes the check. | Documentation mismatch |
| `snapshot`, unchanged source with `chunk=0` and one attempt | A zero chunk cannot copy a nonempty source. The copy loop reads nothing, the logger reports that the source changed, and `InUse` reports an exhausted attempt. The temporary copy is removed. | Misleading error diagnostic |
| `run`, trailing `--quiet-secs` without a value | With an explicit invalid value, the wrapper reports a numeric argument error. With a missing trailing value, it forwards the bare option to the callback and emits no diagnostic. | Option handling edge case |

The fixtures build minimal compound containers in memory. Required format
fields use fixed constants, and arbitrary payload bytes come from seeded
`random.Random` instances. Filesystem tests use only synthetic temporary
paths. Existing stable-read cases provided the baseline for choosing new
inputs.
