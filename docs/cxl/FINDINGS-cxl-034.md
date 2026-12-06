# CLI characterization findings

Severity 1 denotes damaged input or output being accepted or written, or incorrect data being returned silently. Severity 2 denotes a visible failure or incorrect action.

| Function and synthetic input | Expected | Current behavior | Severity |
| --- | --- | --- | --- |
| `check_input("signature-only.rvt")` with exactly eight bytes containing the OLE signature | Return a reason identifying the truncated container. | Returns `None`, accepting a file that has no OLE header body. The existing CLI error suite covers the related `open` behavior. This test isolates the validator. | 1 |
| `best_cached(path)` with a complete cache entry whose source path and size match and whose summary omits `mtime` | The docstring requires the source mtime to match before reuse. | Returns the legacy cache directory without an mtime check. A same-size source update can therefore silently serve an older model. The test pins current behavior because support for legacy summaries may be intentional. | 1 |
| `ensure(path)` with an existing `meta.json` containing `{"phase": "error"}` | Rebuild the incomplete cache before returning its path. | Logs a cache hit and returns the failed conversion directory. | 1 |
| `open_browser(url, headless=True)` on the normal browser path | Pass a headless launch flag to Chromium. | Calls the same browser launcher with the same flags as a normal window. | 2 |
| `prepare([path])` with malformed cached `meta.json` containing only `{` | Rebuild the cache entry and continue preparing the model. | Raises `JSONDecodeError` before starting conversion, aborting preparation. | 2 |

The clearly incorrect cases have strict expected failures. The legacy cache case asserts the current result.
