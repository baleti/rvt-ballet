# cxl-217 rvtfile error paths

The six public functions in `rvtballet/rvtfile.py` have no explicit
`raise` statements. All four public `except` clauses were reached.
There are no bare `except` clauses.

| Function | Error path exercised |
| --- | --- |
| `basic_info` | Stream open and read errors propagate, including interruption. |
| `project_information` | A ZIP member with a bad CRC returns an empty mapping. A permission failure is also swallowed. Interrupts propagate. |
| `saves` | An injected parse error on the second record reaches the handler after the first record has been collected. An interruption escapes the handler. |
| `editors` | A decoder permission failure is swallowed. An interruption escapes the handler. |
| `file_info` | OLE open, directory listing, size, BasicFileInfo access, and modification-time failures propagate. |
| `elements_from_index` | Missing index and generic I/O errors reach the fallback with building enabled and disabled. A rebuild error propagates. A load error outside the caught types propagates without invoking the builder. |

## Defects reproduced by strict expected failures

- Severity 1, `project_information`. The directory lists a project metadata
  stream, but opening it raises `PermissionError`. Expected the access failure
  to reach the caller. Actual result is `{}`, the same result as for an absent
  stream. A bad ZIP member CRC also produces `{}`, hiding damaged metadata.
- Severity 1, `editors`. The decoder raises `PermissionError` on a synthetic
  history stream. Expected the failure to reach the caller. Actual result is
  `[]`, which silently reports no editors.
- Severity 1, `saves`. The second timestamp read raises an injected
  `OSError` after a valid first record. Expected an error instead of a
  complete-looking history. Actual result is the first record alone. In
  `file_info`, an incomplete history can produce incorrect save summaries.
- Severity 1, `elements_from_index`. Loading an existing index raises
  `PermissionError`. Expected the load failure to reach the caller. With
  building disabled, actual result is `None`. With building enabled, the
  wrapper invokes the builder and returns its result. The stub builder writes
  no files. Effects on a real index could not be verified.
- Resource cleanup, `file_info`. Directory listing raises `OSError` after
  the reader opens. Expected deterministic closure before the error reaches
  the caller. The reader remains open while references to it are held,
  including by the exception traceback. The installed OleFileIO implementation
  has a finalizer, so a real reader can close once those references are released.
  The test releases its synthetic handle afterward.

The earlier `test_q11_rvtfile_info.py` already tests malformed ZIP headers,
missing streams, and decoder `ValueError`s. It also records a separate
severity 1 save parser defect: `saves` can accept a synthetic record with
nonzero values in the documented zero fields. A duplicate case was omitted.

## Scope limits

No public raise or except branch was left unreached. The checkout lacks
`rvtfmt`, `elemindex`, and `tests/cfbbuild.py`. Injected dependencies
exercise the wrapper branches, while real decoder failure modes and index
builder cleanup remain unverified.

The four private handlers were outside the requested public-function scope.
`_tune` and `_trim` swallow allocator setup or trimming errors, `_rss_mb`
returns `-1` on sampling errors, and `_paths` swallows failures importing
`plat`. The latter can obscure dependency initialization errors. None of
these handlers parses or writes project data.
