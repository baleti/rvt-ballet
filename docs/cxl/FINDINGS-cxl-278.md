# cxl-278-cli-sequence findings

| Function | Synthetic input | Expected | Actual | Severity |
| --- | --- | --- | --- | --- |
| `ensure` | Current cache directory contains `meta.json` with `phase: building`, then `ensure(source)` runs without force. | Rebuild and publish completed metadata. | Reports a cache hit and returns the incomplete directory. | 1. Incomplete cached output is silently accepted. |
| `best_cached`, `stale_mark` | Read a matching synthetic cache entry with valid summary and metadata. | Each reader closes its file handles explicitly before returning. | Both pass bare file handles to `json.load` and rely on object destruction. The retained handles stay open, and unclosed-file warnings were observed during the initial run. The ordinary Linux descriptor count stayed flat. | 2. File lifetime depends on object reclamation. |

The checkout omits the reader, platform, builder and server. The tests substitute
those boundaries and use synthetic source bytes and cache records. Browser
dispatch and server registration are checked without launching processes or
opening sockets.
