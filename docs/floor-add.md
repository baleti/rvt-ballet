# Floor ADD (experimental, 2024 only)

`tools/rvt_add_floor_gen.py BASE TEMPLATE OUT X0 Y0 W D` adds one rectangular floor (8 records: SketchPlane, VarSketch, Floor, 4 boundary curves, span arrow) by cloning a floor that Revit itself made in the SAME project (TEMPLATE = Revit-made pair of BASE).

Status (Revit 2024 VM, judge1: opens clean, Area readback exact, only the 8 new ids differ):
- Snowdon HVAC (no floors yet), 10x10 and 20x7 ft: PASS
- Snowdon Structural (31 floors), Revit-saved base and original unsaved base: PASS
- Snowdon Electrical: first build FAIL (Area 0). Revit also inserts the floor id into the id list of an overlapping room header; the generator now copies that change (tools/hdrdiff_helper.py). Re-judge pending.

Refuses (clean message, nothing written): template equal to base, template from another project, base ids missing from template, unknown Latest registry layout, unrecognised header change containing the floor id.

Limits: only years/projects with a Revit-made template pair; rectangular boundary; the span-arrow curve differs from Revit's by about 3e-10 in one float; room/area registration for other overlapping elements is unverified.

Optional post-build verify: `RVT_FLOOR_VERIFY=1` runs the reader diff BASE vs OUT (about 4 minutes) and deletes the output unless exactly the 8 new ids were added, none removed and only helper-patched headers changed. Only meaningful when BASE is a Revit-saved file (an unsaved original differs from any Revit-saved output in many headers by Revit's own rewrite).
