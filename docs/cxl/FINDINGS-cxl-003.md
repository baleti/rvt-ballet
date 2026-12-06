# Query output findings

## Embedded TSV delimiters corrupt the table

- Function: `fastquery._tsv`, used by `fastquery._query` for `collect --tsv` and reached through `cli.main`.
- Input: A row with an extra text field containing `before\tafter`, `before\nafter`, or `before\rafter`.
- Expected: A TSV reader recovers one row with the advertised columns and the original text in one field.
- Actual: The command exits 0 and emits each control character literally. The tab adds a field and shifts subsequent values. The newline and carriage return split the row.
- Severity: 1 (wrong data returned silently).

## Non-finite numbers produce invalid JSON

- Function: `fastquery._query` for `collect --json`, reached through `cli.main`.
- Input: A numeric extra field with `float('nan')`, `float('inf')`, or `float('-inf')`.
- Expected: Exit 0 produces a valid JSON document, with non-finite values represented by valid JSON values. An unsupported value can instead produce an explicit error.
- Actual: The command exits 0 with bare `NaN`, `Infinity`, or `-Infinity`. Python's default decoder accepts those extensions. Standards-compliant JSON consumers reject the document.
- Severity: 1 (malformed output written with success status).

## Output behavior covered

Query output goes to stdout by default. The parser exposes JSON and TSV. The tests write through the `fastquery.main(..., say=...)` callback to compare UTF-8 file bytes against CLI stdout.

TSV uses literal quotes and stringifies numbers. Empty strings and nulls share an empty field. The element table also formats bounding-box coordinates to three decimal places in TSV. JSON preserves empty strings, nulls, integer values, and the sign of negative zero. The 10,000-row cases verify the element table's column layout, input row order, and repeat output.
