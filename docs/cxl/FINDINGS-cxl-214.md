# cxl-214 infocli round-trip findings

Each issue has a strict expected-failure test in
`tests/test_cxl_214_infocli_roundtrip.py`.

| Function | Synthetic input | Expected | Actual | Severity |
| --- | --- | --- | --- | --- |
| `_same` via `_ops` | Requested integer `9007199254740992`, observed field repr `"9007199254740993"` | Report a value mismatch for the requested edit | The edit matches. Conversion to float rounds the two integers to the same value. | 1 |
| `_allrec` via `_walk` | A record's string field keeps its first 12,000 characters and changes its final character from `a` to `b` | Report one changed field | Both flattened representations have the same 12,000-character prefix. The differing record is omitted. | 1 |
| `_diff` with `--all-records --ops` | Request `.n: 0 -> 1` on ID 1. The after model also contains a new full record of another class for ID 1, with the header unchanged. | Exit 1 for the unrequested record addition | Exit 0. The all-records result counts the addition, but the ops verdict ignores it. | 1 |
| `_allrec` | Identical named scalar fields in opposite dictionary insertion orders | Return an empty `differing` map | Returns a differing entry with zero changed fields. A plain all-records diff can count that entry as unexpected. | 1 |
| `_scan_cached` | Scan metadata with a seeded integer key in `subcategory_names` | Fresh and cached results preserve the same integer key | The warm cache returns its decimal string as the key. An integer lookup silently misses. | 1 |

The six property tests run 300 deterministic cases each. They cover display
precision, JSON metadata and NPZ arrays through cache save/load/refresh,
record comparison reversal and JSON edit matching, flattening limits,
header comparison reversal and allow-list normalization, and grouped-count
reference and output normalization. Boundary cases exercise empty data and
sizes around the 20-, 40-, 60-, and 64-item limits. The formatter rounds to
three decimal places by design. The module has no project edit or undo
operation, so reversal is tested by swapping the before and after inputs.
The native extractor is a stand-in, and cache files contain synthetic
data in pytest's temporary directory. No project file is opened or created.
