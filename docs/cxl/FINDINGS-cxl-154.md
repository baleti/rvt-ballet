# cxl-154 fastquery integration findings

The tests build synthetic compound files in memory and run the public
`fastquery.main` elements query against temporary copies. The query uses the
real OLE sector reads, segment walker, zlib inflation, `rvtfile` record
reduction, `categories` resolution, and `stable` guard. A test adapter supplies
schema and element IDs and decodes synthetic JSON records because the native
Revit schema and decoder dependencies are absent from this checkout. The tests
use `pytest.importorskip` for olefile and NumPy.

For 100 fixed seeds, an independent checker calculates the complete expected
JSON rows from the generated source records. The tests also check the gzip
members with `gzcheck`, exercise the fork worker path where available, and
compare the full input bytes before and after every query. An injected
`rvtfile._reduce` exception after one successful reduction returns exit 1
with a diagnostic and emits no answer.

## Confirmed defects

- **Severity 1. `fastquery.inflate_run` silently accepts a damaged gzip
  length trailer.** The middle member has one bit flipped in ISIZE, with its
  deflate stream and CRC intact. `gzcheck.member_report` identifies member 1 as
  damaged. The CLI should warn about one damaged member and exit 3, as it does
  for a CRC mismatch. With the zlib path selected, it emits an answer, exits 0,
  and prints no warning. Covered by `test_isize_damage_is_reported`.
- **Severity 1. `fastquery.main` emits an answer before the closing
  `stable.guard` fingerprint check.** The test injects a different hash on
  the closing fingerprint while preserving the input bytes and metadata.
  The guard should report a change, exit 75, and withhold the answer. The CLI
  exits 75 and reports the fingerprint change, but the complete JSON answer
  has already reached the output callback. A consumer can receive potentially
  stale rows before the final validation. Covered by
  `test_closing_guard_failure_withholds_answer`.
