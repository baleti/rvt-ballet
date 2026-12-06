# cxl-008 findings

## Severity 1: Ambiguous category lookup silently returns one ID

- Function: `rvtballet.fastquery._cat_id`
- Input: the synthetic name `Copper Beams`, reached through a parsed command
  alias, with category IDs 101 and 104 sharing that name.
- Expected: a `ValueError` identifying the ambiguity and listing both candidate
  IDs.
- Actual: the function silently returns 101, the first matching ID. Changing
  the table order can change which category is selected.
- Regression: `test_ambiguous_alias_lists_all_candidate_ids` is a strict xfail.

## Coverage

`aliases.load` parses command shortcuts and `categories.subcategory_names`
extracts names from category records. The category lookup and JSON loader live
in `fastquery.py`. The tests use synthetic command arguments as category
queries and check collisions within that fixture. The checkout has no
dedicated category alias registry to audit.

Alias parsing strips Unicode whitespace and lowercases the text. Category
lookup lowercases names and treats surrounding whitespace and different
Unicode compositions as distinct inputs. The tests record that behavior.
The shipped JSON is read only to validate its shape and IDs, including
duplicate keys that ordinary JSON decoding would discard.
