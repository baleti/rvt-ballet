# CXL-221 fastinfo error paths

`fastinfo.py` defines only `scan` and re-exports six public helpers from
`rvtfile.py`. There are no explicit `raise` statements or `except` clauses in
the shim, and no explicit `raise` statements in the six helper bodies. Every
`except` clause in those helpers was reached.

| Public function | Error path exercised |
| --- | --- |
| `scan` | Propagates the delegated scan's OSError, PermissionError, and KeyboardInterrupt. |
| `basic_info` | Propagates a BasicFileInfo stream read failure. |
| `project_information` | Its `except Exception` returns an empty dictionary on a stream permission failure or a ZIP member CRC failure. KeyboardInterrupt escapes. |
| `saves` | Its `except Exception` returns an empty list on a decoder OSError. KeyboardInterrupt escapes. |
| `editors` | Its `except Exception` returns an empty list on a decoder OSError. KeyboardInterrupt escapes. |
| `file_info` | Propagates a container-open PermissionError. |
| `elements_from_index` | Its load handler returns None with build disabled and calls the builder with build enabled. Load interrupts and builder failures escape. |

No public raise or handler branches were unreachable. The tests substitute
the scan delegate, OLE open, history decoder, and index backend at their
respective boundaries. The production scan and index build paths cannot be
verified end to end in this source-only checkout. In particular, the index
backend is absent, so cleanup of files created by a real failed rebuild
remains unverified. The tests check input preservation and directory contents
for the operations they exercise.

## Confirmed bug

- Severity 1. `project_information` receives a container that advertises
  ProjectInformation and supplies an otherwise readable ZIP whose member
  bytes fail the stored CRC. Expected a `BadZipFile` with a CRC diagnostic.
  Actual result is `{}`, the same result as for absent metadata. The
  strict xfail independently verifies that the standard-library ZIP reader
  detects the corruption. `file_info` uses this result as its project
  metadata.

## Other swallowed exceptions

- `project_information` also collapses permission and other stream errors
  to empty metadata.
- `saves` and `editors` silently turn read or decoder failures into empty
  history. If parsing fails after records have been appended, `saves` can
  also return a partial list without a diagnostic.
- `elements_from_index` treats all load OSErrors as reasons to return None
  or rebuild, including an unreadable index. The actual index format and
  builder behavior were outside the synthetic tests.
- There is no bare `except:` in the shim or its public re-exports.
  The private helpers `_tune`, `_trim`, `_rss_mb`, and `_paths` catch
  `Exception` for optional runtime setup or diagnostics. Their handlers
  are outside the public branch inventory.
