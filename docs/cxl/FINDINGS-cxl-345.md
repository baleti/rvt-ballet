# cxl-345-rvt-judge1-boundary

## Severity 1 findings

| Function and input | Expected | Actual |
|---|---|---|
| `parse` / `verdict`: An output EH record carries a nine-digit hash whose first eight digits match the control. | Reject the malformed hash record. The missing hash for the unchanged element should prevent PASS. | The regex consumes the eight-digit prefix, silently drops the ninth digit, and the verdict is PASS. |
| `judge_batch`: 21 otherwise unexplained changed hashes. The diagnostic reopen confirms that the first 20 fluctuate in the control. ID 21 remains changed only in the output. | Keep FAIL until there is proof for all 21 changes. | The diagnostic ID list is capped at 20. The PASS check compares the proof against that same capped list, so it clears the verdict without accounting for ID 21. |
| `judge_batch`: One changed hash is proven volatile on the diagnostic control reopen. The output also has one undeclared missing element or one undeclared new element. | Ignore the volatile hash and keep FAIL for the independent change in element membership. | The diagnostic PASS branch skips the remaining membership checks and returns PASS for both variants. |

## Severity 2 finding

The CLI with just `--batch` raises `IndexError` when it looks up the missing
CASES.tsv argument. It should exit with usage information, as single-case mode
does for insufficient arguments.

All five reproductions are strict expected failures. The suite observed no leaked
`struct.error`, `OverflowError`, or `MemoryError`.

## Boundary inventory

| Area | Numeric limits and comparisons |
|---|---|
| SHA and guest protocol | SHA read size `1 << 20` and EOF. Guest hash equality and exact length 64. Retry defaults 3 and 2, zero attempts, and early return with large retry counts. The year comparison switches ID types at 2024. Guest timing values include 60, 600, 900, 420, the default 1500, and the timeout override at zero. Fixed call-site timeout values are checked at the call boundary. |
| Text parsing and serialization | EH width 8, both COMPARE counts against zero, unsigned decimal fields for BBOXNULL, timing, hashes, details, classes, volatility, and readbacks. BBOXNULL equality includes the example count 1510. IDs and numeric expectations include 0, -1, and values around signed and unsigned 32-bit limits and the signed 64-bit upper boundary. Twin records use character 30 and reject a value containing character 30 or the pipe separator. |
| Verdict | Readback failures at zero and above, hash equality, allowlist and volatile set differences, adjacent generated IDs, and the strict cap of twice the number of shifted IDs. Percentage denominator floor 1 and percentage scale 100 with four decimal places. Error excerpts 120/160, failure list 3 with width 80, and ID excerpts 5 and 10. |
| Batch and CLI | Exact string switches at 1, SHA prefixes 8/12/16/24, explain limits 20/160/600, twin limits 8/10/150, and verdict codes 0/1/2/3 with both CLI modes. Single-case argument boundaries 5 and 6, and batch argument positions 2 and 3. |
| Structural constants | Result group indices, fixed prefix offsets, argument positions, and one-split operations are exercised by protocol records and argument layouts. Dates, sample IDs, and historical timing descriptions in comments are descriptive. The module has no page or sector sizes, struct formats, integer division, or remainder operations. Its percent operators format strings. |

The fixed SHA prefixes are checked against independently generated digests.
Payloads larger than the SHA chunk boundary by one byte are sufficient to
exercise the next read. Multi-gigabyte allocations and retries without an
early exit are outside the offline sweep. The source-only checkout lacks the
Revit guest script and VM, so the tests verify guest calls and Python verdicts
with stubs. They cannot verify how Revit accepts or rejects forwarded extreme
values.
