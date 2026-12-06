# cxl-283 rvtfile numeric boundary sweep

| Severity | Function and input | Expected | Observed |
| --- | --- | --- | --- |
| 1 | `saves`, a complete record with timestamp 1700000000 and either reserved u32 set to 1, 2**31-1, 2**31, or 2**32-1 | Drop the record because both reserved words must be zero per the record layout | Returns a save tuple for each malformed record. Only the trailing length and timestamp are checked. |
| 1 | `_plausible(257, 1)` and `_plausible(2**32 + 1, 4)` | Reject values that require more bytes than their declared raw ID width | Returns True in both cases. `_sc` subtracts the width modulus once and returns 1, so the signed-32 check accepts the wrong ID. |
| 2 | `_sc(0, 2**63)` and `_plausible(0, 2**63)` | Refuse an unusable width with ValueError, as for nonpositive widths | Leaks OverflowError from the integer shift on the verification runtime. |

Each finding has a strict expected-failure test.

## Boundary inventory and scope

- `_tune` and `_trim` forward fixed libc values -8, 1, and 0. The tests record the calls and exercise the thread default of 1 and preservation of existing environment strings. The libc values are fixed, with no caller-supplied numeric arguments.
- `_rss_mb` reads field index 1, multiplies by the externally supplied page size, shifts by 20, and returns -1 on failure. The sweep covers the missing field, page and MiB neighbors, and wide page counts with small synthetic statm strings.
- `basic_info` compares the byte offset with zero and splits at most once per line. `project_information` reads ZIP member index 0 and regex group 1. UTF-16LE and UTF-8 are encodings. ZIP limits belong to the standard library and CFB sectors belong to the external reader. The module sets no sector size or ZIP size limit.
- `saves` and `editors` scan printable ASCII 0x20 through 0x7e with zero high bytes and a minimum run of 3. Saves require 20 bytes after the match and read a 4-byte little-endian unsigned timestamp at offset 16. The strict time gates are 1000000000 and 2200000000. Editors require 3 consecutive ASCII letters and cap the filtered list at 30. Existing tests already exercise the 19-byte truncated tail and the time endpoints. Integers outside u32 are exercised through byte representations because the on-wire field cannot hold those values.
- `_sc` uses 8 bits per byte, a sign bit at 8*W-1, and a modulus of 2**(8*W). `_plausible` uses the inclusive lower and exclusive upper signed-32 endpoints. The sweep extends existing cases with new sign and modulus neighbors, additional widths, wide values, and invalid widths. Positive widths near 2**31 and 2**32 would require multi-gigabyte integers and were omitted. The 2**63 width fails before allocation on the verification runtime.
- `file_info` passes through the reported file size, adds 1 per partition, and includes save counts and date fields when the save list is nonempty. Tests use synthetic stat values and no project files. Modification-time conversion is limited by the platform clock API. `elements_from_index` passes through numeric values around the documented -1 and -(2**62) sentinels. It delegates index sizing and cache validation.
- `_paths` and `_reduce` have no numeric gates. Dates, timing measurements, example file sizes, and the library soname are descriptive or fixed strings.
