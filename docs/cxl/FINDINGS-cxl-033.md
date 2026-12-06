# cxl-033 CLI type and value robustness

The suite calls all 12 module-level functions in `rvtballet/cli.py`. The
module has no underscore-prefixed helpers. The nested functions in `main`
close over server and conversion state. Each tested call has a two-second
POSIX alarm. The fixture uses seeded synthetic data, confines CLI file
opens and filesystem mutations to `tmp_path`, and substitutes recording
stubs for browser, subprocess, server, and converter integrations.

| Severity | Function and input | Expected | Observed |
| --- | --- | --- | --- |
| 1 | `best_cached`, matching path and size with null or NaN `mtime` and phase `done` | Reject an entry without a valid matching timestamp. | Returns the cache directory. Null bypasses the comparison and NaN makes the rejection comparison false. |
| 1 | `ensure`, cached `meta.json` with phase `building` | Rebuild an incomplete conversion before returning the model directory. | Logs a cache hit and returns the incomplete directory. |
| 1 | `ensure`, truthy non-boolean `force`, including negative integers, NaN, and text | Preserve the current cache or reject the argument. | Runs conversion and replaces the current cache, removing a synthetic marker from the old directory. |
| 1 | `dir_size`, empty or overlong path in text or bytes form | Report invalid input. | Returns zero, which is also the size of an empty directory. |
| 2 | `check_input`, integer too large for a file descriptor | Return a one-line validation reason. | `os.path.exists` raises `OverflowError`. |
| 2 | `model_dir`, `best_cached`, and `ensure`, bytes path to a synthetic file | Handle a filesystem bytes path as the equivalent text path. | The basename is bytes and concatenation with a text suffix raises `TypeError`. `best_cached` fails before checking existence. |
| 2 | `open_browser`, non-text URL with a Hyprland workspace and no platform command | Handle the input consistently with the backend path or reject it before forming the fallback command. | The browser stub receives the URL on the ordinary path, while the Hyprland fallback raises `TypeError` when adding it to `--app=`. |
| 2 | `main`, non-text tokens such as `None`, NaN, or nonempty bytes following `open` | Exit with CLI usage status 2. | `argparse` raises `TypeError`. |
| 1 | `prepare`, a bare nonempty filename string | Reject the scalar or process it as one filename. | Iterates the filename character by character and prints a missing-file message for each character. |
| 2 | `prepare`, completed cache with `summary.json` containing an array | Continue with unavailable element counts, as with unreadable summary data. | Calls `.get` on the array and raises `AttributeError`. |

Known regressions above use strict expected failures. Immediate argument
rejections from Python's path or iteration protocol are checked separately
from exceptions escaping later in a call. The CLI's `SystemExit` statuses,
path-related `OSError` and NUL-path `ValueError`, and helper return
conventions come from the implementation and its stdlib calls. The existing
CLI tests already cover a truncated OLE header reaching conversion, so this
suite does not repeat that case.
