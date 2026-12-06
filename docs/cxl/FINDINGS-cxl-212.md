# cxl-212 CLI round-trip findings

| Function | Synthetic input | Expected | Actual | Severity |
| --- | --- | --- | --- | --- |
| `best_cached` | A completed cache entry matches the source path and size (512 bytes), but its summary omits `mtime`. The current source mtime is 10. | Return `None` because the cache entry cannot establish that it represents the current source. | Returns the old cached model. A same-size source update can silently display stale data. | 1 |
| `main` viewer URL callback (`ready`) | `serve` receives a model directory whose basename is `model<TAB>name`. | The emitted URL decodes to a fragment containing the original tab. | The tab is interpolated directly and URL parsing drops it. The decoded model ID is `modelname`. | 1 |
| `prepare` | A cached model has the path `/synthetic/with space.xrt`. | The printed READY command parses with one model path followed by `--sheets`. | The shell splits the path into two arguments. | 2 |
| `open_browser` | Hyprland workspace `1` and a viewer URL with a fragment ending in `caf\u00e9` (the final character is U+00E9). | Pass a Lua command string that preserves the URL. | The generated Lua source contains the JSON escape `\u00e9`, which Lua rejects because its Unicode escapes require braces. | 2 |

Each counterexample has a strict xfail. Passing properties use 300 seeded
cases per property and include empty values where supported, URL and shell
metacharacters, Unicode, and sizes around powers of two and the 512-byte
boundary. They cover argument normalization and replay, documented command
aliases, viewer URLs, Hyprland environment and command construction,
conversion progress JSON, cache publication and reuse, and READY commands.

Reader, converter, server, browser, and delegated command boundaries are
simulated in this source-only checkout. Model edit and undo semantics live
behind the delegated edit command. The CLI has no model-edit inverse of
its own. The cache key is a hash and the diagnostics intentionally truncate
text, so their tests check stability or the formatted output.
