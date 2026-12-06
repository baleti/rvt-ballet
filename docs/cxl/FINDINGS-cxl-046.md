# Category characterization findings

## Family category lost after four parent links

`resolve` receives a `Family` with element ID `30` and a missing header
category (`NOCAT`). Its `FamilySurrogate` points to category `10`. Three
parent links (`10 -> 11 -> 12 -> -220`) return `[-220]`. With four links
(`10 -> 11 -> 12 -> 13 -> -220`), the expected result is still `[-220]`,
but the actual result is `[NOCAT]`. The loop reaches `-220` on its final
iteration and exits before checking it. This is severity 1 because the
wrong category is returned silently. The four-link case is a strict xfail.

## List inputs to `kind` use exact membership

Class names are normally strings, where `kind` searches for substrings.
Passing `["Material", "Sketch"]` returns `"sketch"` because the sketch group
has priority, while `["CustomSketch"]` and `[]` both return `"other"`.
This permissive behavior for non-string inputs is characterized as-is.
