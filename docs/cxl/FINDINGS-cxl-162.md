# cxl-162 stable mutation findings

Each parameter checks the original behavior, then applies the same assertion to a temporary source copy containing one mutation. All 23 listed mutants failed that assertion. CFB and zero-block inputs use in-memory sector images or byte buffers. Snapshot tests use seeded payloads in pytest's temporary directory.

| Function | Condition or boundary | Input and expected behavior |
| --- | --- | --- |
| `cfb_check` | Nonzero declared DIFAT count | A zero count prevents following the first DIFAT link. |
| `cfb_check` | DIFAT read shorter than one sector | A one-byte short read raises `Damaged` with the truncated DIFAT diagnostic. |
| `cfb_check` | Trim the collected FAT sector list to the declared count | Extra DIFAT entries are ignored once enough FAT sectors are listed. |
| `cfb_check` | Last used sector exceeds file size | A used sector ending exactly at EOF is accepted. |
| `cfb_check` | Directory FAT index at or above the available count | Directory sector 128 falls outside a single 128-entry FAT sector. |
| `cfb_check` | Directory FAT entry equals the free marker | An in-range directory start marked free is rejected. |
| `_zero_blocks` | Fewer than three sample spans | A small, single-span input skips tail sampling. |
| `_zero_blocks` | All-zero 64 KiB tail | The full-tail diagnostic takes precedence over the final-page diagnostic. |
| `_zero_blocks` | Final-page offset | A zero final page preceded immediately by a nonzero byte is detected. |
| `_zero_blocks` | At least 4096 bytes read | An all-zero read of exactly 4096 bytes qualifies. |
| `_zero_blocks` | Every byte equals zero | A final page with one nonzero byte is accepted. |
| `_zero_blocks` | At least two zero spread blocks | Exactly two zero spread blocks trigger rejection. |
| `sample_hash` | Full-hash setting equals `1` | Setting `0` produces the sampled digest, including its span prefix. |
| `sample_hash` | Continue while the offset is below size | A read ending exactly at the reported size requires no EOF probe. |
| `sample_hash` | Empty read exits the full-hash loop | Early EOF returns the digest of bytes read so far. |
| `sample_hash` | Advance by bytes actually read | Short nonempty reads are followed at the next unread offset. |
| `wait_quiet` | Clock skew requires age strictly below -300 s | A file exactly 300 s in the future is treated as recently modified. |
| `wait_quiet` | Skew suppresses the recent-modification check | A file 301 s in the future proceeds to the settle check. |
| `wait_quiet` | Skew also prevents skipping the settle sleep | A file 301 s in the future still settles if quiet is -400 s. |
| `wait_quiet` | Side-file check requires a nonzero quiet period | A fresh side file is ignored with quiet set to zero. |
| `snapshot` | Free space is strictly below size plus 64 MiB | Exactly the required capacity permits the copy. |
| `snapshot` | Copy size equals source size | A copy fingerprint with a size mismatch is rejected even when its digest matches. |
| `snapshot` | Copy digest equals source digest | A copy fingerprint with a digest mismatch is rejected even when its size matches. |

## Mutation limits

All selected mutants were killed. Removing the settle condition's skew check
initially survived the positive-quiet case. The negative-quiet case reaches
the comparison and kills the mutant.

Two guards have no distinct effect under ordinary module inputs. In
`_zero_blocks`, `size > 65536` is already implied by reaching that point
with the default sampling constants. In `cfb_check`, removing `last >= 0`
from the file-size check has no effect. The lowest possible value, -1, would
require just one sector, and a FAT read that reaches the check has already
established at least that much data in a stable file. The remaining module
conditions were outside this targeted run.

## Bugs reproduced by strict expected failures

- **Severity 1, damaged file accepted.** In `cfb_check`, the header declares one DIFAT sector. That sector links to a second sector and has no FAT entries. The second, undeclared sector supplies the only FAT entry. Expected `Damaged` because the declared chain provides an incomplete FAT list. Actual acceptance occurs because `guard <= ndifat` allows one extra iteration.
- **Severity 1, damaged file accepted.** In `cfb_check`, the directory start is the end-of-chain marker despite the presence of an otherwise usable FAT. Expected `Damaged` because the header supplies no directory start sector. Actual acceptance occurs because the marker skips directory validation.

Verification used `python3 -m pytest -q -p no:cacheprovider tests/test_cxl_162_stable_mutation.py` and returned 23 passed and 2 xfailed.
