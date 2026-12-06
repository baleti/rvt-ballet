# cxl-276-segedit-sequence findings

## Scanner retains its last reader and descriptor

- Function: `occurrences_in`, also reached through `occurrences`.
- Input: Serial scans across alternating synthetic segment streams, including
  a scan that raises `Refused` on a damaged member CRC. The final scan reads a
  valid three-member stream.
- Expected: The scan returns the model's offsets or raises the expected
  refusal, then releases the reader. The module-level container sizes and
  Linux process descriptor count return to their pre-scan values.
- Actual: Results and refusals match the model. After the final successful
  scan, `_SCAN` retains one `sp` entry and the process has one extra open
  descriptor. The next scan replaces the previous reader, so the observed
  retention is bounded to one reader in this sequence.
- Severity: 2 (resource retention). The module-state and descriptor assertions
  are strict xfails, with the descriptor check skipped outside Linux.

The tests use synthetic sector bytes and the real lightweight scan reader.
The journal and version tests bypass session construction, which needs the
external model decoder. Savegate locking and full project writes are outside
the coverage of this source-only checkout.
