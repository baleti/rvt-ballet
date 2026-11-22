# Duplicate type across partitions (design note, 2025 Autodesk samples)

Status: not implemented. `tools/rvt_dup_type_gen.py` and `tools/rvt_dup_type_mut.py` refuse cleanly when the
symbol and its surrogate record live in different element partitions (nothing is written).

## What a Revit duplicate writes (2024 pair, decoded)
1. New symbol record (clone of the source symbol) with a fresh id, new name string.
2. New surrogate/type-info record that points back to the symbol.
3. Id appended to Global/Latest id list; ElemTable entry; History/DocumentIncrementTable counters bumped.

Both records are appended to ONE partition (the newest element partition). The generator assumes the source
symbol and the surrogate it clones sit in the same partition, so it can rebase their internal pointer indexes.

## What differs in 2025 samples
The source symbol and surrogate sit in different partitions. Their `ptr` slots are partition-local indexes,
so a naive clone points at the wrong object.

## Plan
1. Parse source symbol from partition A and surrogate from partition B separately (reader already can).
2. Choose target partition T = newest element partition. Allocate both new records there.
3. Rewrite every partition-local pointer inside the clones: pointers into A/B become explicit (id) references
   or are re-resolved to T-local slots; symbol <-> surrogate pointers use the new T slots.
4. Update Global/Latest, ElemTable and counters exactly as in the same-partition case.
5. Gate: reader trace of both new ids must resolve, untouched partitions byte-identical, then Revit VM open and
   readback of the new type name and family.
Smallest prototype: one Autodesk 2025 symbol, Revit-made pair via `duptype:` op in tools/rvt_diff_vm.py to
confirm where Revit places both records and whether it rewrites pointers.
