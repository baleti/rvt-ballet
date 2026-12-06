# cxl-052 fastinfo characterization

## Confirmed bugs

| Function | Synthetic input | Expected | Actual | Severity |
| --- | --- | --- | --- | --- |
| `project_information` | A ZIP member with valid XML containing a commented-out `Author` before the real `Author` element | Return the author from the element | Returns the author from the comment, silently reporting the wrong metadata | 1 |
| `saves` | A record with a two-letter UTF-16LE username, the documented separator and ID fields, and an in-range timestamp | Return the username and timestamp | Returns an empty list. A mixed table retains the longer names and silently drops the two-letter name. | 1 |

Both bugs have strict expected-failure tests. The mixed save table also pins the
current partial result.

## Compatibility observations

- `basic_info` finds the first UTF-16LE `Worksharing` byte sequence anywhere in
  the stream. A synthetic key with extra characters before that token is returned
  as `Worksharing`, so the field name is shortened. Whether a production header
  can contain such a key is unverified.
- `project_information` omits an `Author` element with an attribute. Its
  pattern requires the bare opening tag. Whether Revit writes attributes on
  these fields is unverified.
- `saves` and `editors` propagate `ModuleNotFoundError` when the decoder is
  unavailable. Errors after the import, including malformed decoder results,
  can yield an empty list.
- `scan` forwards only the path, logger, and element flag. A progress callback
  is never invoked, and `counts=False` and `workers=1` supplied through the
  shim leave the backend defaults in effect.

The seven public functions are exercised through `fastinfo`. ZIP members are
built in memory. Compound-stream access, decoder results, file metadata, index
lookup, and scan delegation use test doubles. The checkout lacks
`rvtballet.elemindex`, so the index cases verify the wrapper's contract with an
injected backend.
