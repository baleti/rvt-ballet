# cxl-218 rvtfile round-trip findings

| Function | Synthetic input | Expected | Actual | Severity |
| --- | --- | --- | --- | --- |
| `basic_info` | UTF-16LE line `Description: UFQgAIpeGAQC Worksharing` (seed 218199) | Preserve the Description field and its full value. | Returns an empty mapping. The parser starts at the occurrence of `Worksharing` inside the value. | 1, silently drops metadata. |
| `_reduce("CategoryElem", ...)` | A record with `m_pCategory.obj` holding `m_name="wCmBOcUVIleB"` and `m_parentCategoryId=-102` (seed 218499). | A second reduction preserves both flattened fields and the record ID. | The first pass extracts both fields. The second returns empty fields because the nested source was removed. | 1, silently drops category data. |
| `saves`, `editors` | A valid synthetic save record with the name `\u00e9xFulmsUwusYT` encoded as UTF-16LE, at Unix time 1700000000 (seed 218599). | Both readers return the complete user name, with the timestamp in `saves`. | Both return `xFulmsUwusYT` as the user name. The printable ASCII scan starts after the first character. | 1, silently returns the wrong user name. |
| `saves` | Existing regression test: `Alice` followed by five little-endian u32 values `(1, 1, 2, 1, 1700000000)`. | Reject the record because the two documented reserved words must be zero. | Returns `[("Alice", 1700000000)]` after checking only the candidate name, remaining length, and timestamp range. | 1, accepts a damaged record. |

The new counterexamples are strict xfails. The reserved-word case is already
covered by `test_saves_rejects_invalid_record_layout` in
`tests/test_q11_rvtfile_info.py`, which still fails on its own.

The seeded properties exercise independent fixture writers, signed-byte
conversion, record projection, and repeated decoder setup. Save history and
file metadata use in-memory stream adapters. The index test covers the wrapper's
build/load projection with an in-memory index. Actual OLE reading, RVT
compression, and index persistence are outside these tests. The module exposes
readers and projections, with no file writer or apply/undo operations. No
commutation contract is documented. The tests check plausibility before and
after signed conversion, and verify that reversing save records preserves the
date extrema while respecting stream order in save lists and editor ties.
