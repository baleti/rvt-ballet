# cxl-216 stable round-trip findings

## Severity 1: FAT link beyond EOF is accepted

- Function: `cfb_check`.
- Input: Seed 21605, a 1,536-byte version 3 CFB with 512-byte sectors. Sector 0
  holds the FAT and sector 1 holds the root directory. Replace the FAT entry
  for sector 1 with the link value 2. Sector 2 starts at EOF.
- Expected: Raise `Damaged` because the directory chain references a missing
  sector.
- Actual: Returns `None`, accepting the damaged container. It bounds the
  highest occupied FAT entry index, but does not bound that entry's link value.
- Regression: `test_fat_link_past_end_is_rejected` is a strict xfail.

## Property coverage

Each property uses 300 seeded cases. Coverage includes snapshot-of-snapshot
byte equality and cleanup, validation through a guard, fingerprint restoration
after undoing a byte edit and resetting mtime, full hashing against a one-shot
digest, both quiet-option spellings and stripped argument replay, side-file
filtering across listing permutations, and repeated stale-snapshot cleanup.

The module provides no standalone serializer, general load/save pair or
editing API. Snapshot equality in the tests is based on reading back the
bytes. Internally, snapshot acceptance uses size and sampled content by
default, as described in the function docstring. The module overview's
reference to a full-copy comparison overstates that default check.
