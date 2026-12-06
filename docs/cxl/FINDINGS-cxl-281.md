# cxl-281-stable-boundary

Severity 1 means a damaged file is accepted or a wrong result is returned
silently. Severity 2 means an unchecked exception interrupts the operation.

| Severity | Function and input | Expected | Actual |
| --- | --- | --- | --- |
| 1 | `cfb_check`, DIFAT count 1, with the required FAT ID available only in the second DIFAT sector | Raise `Damaged` when the declared one-sector budget is exhausted. | The loop uses `guard <= ndifat` with a zero-based counter. It follows the second sector and accepts the file. |
| 1 | `cfb_check`, directory start set to `0xFFFFFFFA`, `0xFFFFFFFB`, `0xFFFFFFFE`, or `0xFFFFFFFF` | Reject a reserved or sentinel value in place of the required directory sector ID. | The directory check runs only below `0xFFFFFFFA`, so the file passes. |
| 1 | `cfb_check`, 1,536-byte file with 512-byte sectors and directory FAT entry pointing to sector 2, 3, or a large regular sector ID | Reject a FAT link whose target lies beyond EOF. | The size check uses the position of the last non-free FAT entry, and the directory check only checks that the entry is non-free. The link target is beyond EOF and the file passes. |
| 2 | `wait_quiet`, a continuously recent file, default floating-point backoff, and 1,025 retries | Cap delays at 30 seconds and ultimately raise `InUse`. | At attempt index 1,024 the multiplication converts `2**1024` to float and raises `OverflowError` before the cap. |
| 2 | `snapshot`, `chunk=sys.maxsize + 1` with a nonempty source | Reject the unrepresentable chunk with a clear argument error. | The buffered read raises `OverflowError`. The regression uses a real buffered reader backed by an in-memory stream. |

## Boundary inventory

- Sampling and fingerprinting exercise the 196,608-byte cutoff, 65,536-byte
  head and tail, 4,096-byte spread blocks, the 16 samples and 17-step divisor,
  and the 997-byte jitter modulo 4,096. Hash tests check the 16-byte digest,
  both unsigned 64-bit hash fields, the 8 MiB full-read step, EOF, and the
  exact full-hash switch. Identity comparison exercises zero inode/device
  wildcards.
- Timing tests cover the five-second quiet default, four-digit backup name
  slice, inclusive -60-second side-file floor and custom upper limit,
  -300-second clock skew, nanosecond conversion, first-two-field settle
  comparison, 0.2-second settle default, six retries, doubling from one
  second, the 30-second cap and side-file window floor, and the three-name
  diagnostic slice.
- Zero scanning covers the three-span minimum, the 4 KiB returned-length
  minimum, the 64 KiB tail gate and KiB diagnostic, the two-spread-block
  threshold, and the exact zero-block override switch.
- CFB tests vary the header length and signature gate, 16-bit sector shift,
  both sector geometries, 109 header FAT IDs, 32-bit counts and sector IDs,
  reserved and free sentinels, DIFAT traversal count, four-byte FAT words,
  FAT quotient and remainder, and the last-sector EOF calculation.
- Snapshot tests cover free-space multiplication, 64 MiB of headroom, MiB
  reporting, six-hour stale age, owner-only mode, three attempts, size and
  hash comparisons, and chunk sizes around 8 MiB and the platform read-size
  limit. CLI tests exercise both quiet-option spellings and operand parsing.
  Existing tests already cover the guard-disable switch and status mapping.
- Fixed signature bytes, wire-field offsets, tuple indices, and status
  codes are exercised as layout or output contracts. Integer limits outside
  an on-disk field's unsigned range have no encoding. Huge file sizes use
  bounded virtual reads, and simulated clocks and sleep callbacks keep
  retry tests independent of elapsed wall time.

The scoped sweep observed no leaked `struct.error` or `MemoryError`. It
does not measure allocation behavior under real memory pressure.
