# cxl-043 rvtfile characterization

- **`editors`, severity 1.** A UTF-16LE editor name starting with U+00C9
  should retain that character. The ASCII matcher silently drops it and
  returns the remaining name as though it were a different editor. The
  characterization records the truncated output, and a strict xfail checks
  preservation.
- **`file_info`, severity 2.** A successful summary of an in-memory OLE
  stand-in should explicitly close the reader it opened. The reader remains
  open at return in the stand-in. A strict xfail checks explicit cleanup.
  The test measures ownership and cleanup calls. Actual descriptor lifetime
  depends on the OLE implementation and runtime.
- **`project_information`, severity 1 if these XML forms occur in a model.**
  The in-memory ZIP contains an Author element with an attribute and a title
  containing an inline element. An XML text reader could recover both values.
  The current pattern silently omits both and returns the plain ClientName
  field. The test pins the observed behavior because the supported XML
  schema is unavailable in this checkout.
- **`saves`.** A complete record followed by a record missing its final
  timestamp byte returns the complete record as a normal list with no
  diagnostic. The test pins this behavior. The docstring does not specify
  whether the helper should reject a truncated table or recover its prefix.

The OLE reader, decoder and index backend are in-memory stand-ins. The ZIP
parser runs on a real archive assembled in memory. These tests exercise the
public helpers without checking production container or backend compatibility.
