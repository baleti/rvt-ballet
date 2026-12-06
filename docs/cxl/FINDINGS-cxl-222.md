# cxl-222 fastinfo round-trip findings

## CategoryElem reduction loses data on a second pass

- Function `fastinfo._reduce('CategoryElem', record)`, implemented in
  `rvtballet.rvtfile`.
- Input fields `{'m_ownerId': 7, 'm_pCategory': {'m_name': 'Walls',
  'm_parentCategoryId': -42}}`. Wrapping the category in `{'obj': category}`
  has the same result.
- Expected fields after either pass are `{'m_ownerId': 7, 'm_name': 'Walls',
  'm_parentCategoryId': -42}`. The first pass returns those fields. The
  second pass returns `{'m_ownerId': 7}` because the first pass removed
  `m_pCategory` and the keep list omits the two flattened fields.
- Severity 1. A second reduction silently returns incomplete category data.
  Both input shapes are covered by strict xfails.

## Property coverage

`fastinfo.py` is a compatibility shim. Its re-exports provide read-side
parsers and projections. The tests supply synthetic formatters for the
BasicFileInfo and ProjectInformation streams, a save-record encoder with an
in-memory decoder stand-in, and the standard library's fixed-width signed
integer encoder. The properties cover canonical reparsing, signed ID
normalization and plausibility, record projection, save/editor read order,
and the documented scan delegation at the call boundary.

The shim exposes no file writer or apply/undo API. `saves` reads save history,
and `elements_from_index` delegates index loading and building to
`rvtballet.elemindex`, which is absent from this checkout. The tests exercise
the shim without a project file, external decoder, or persistent index.
