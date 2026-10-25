# edit-lab next steps (priority order), 2026-10-19
1. [needs VM] multi-partition end-to-end with CLI defaults (nextbatch6.sh: Electrical 2026, Site 2026); then matrix.py reruns for 54/56/58/59 (2026) and 44/45/47 (2024).
2. [needs VM] rotation BREP=2 (face-frame blocks only): build work/t40.rvt (remote-host), readback rb_rotg.cs + rb_sol.cs; target volume 46.333, x extents -71.366..-68.634, bbox as Revit's.
3. add door/window into a wall (hosted): copy of a hosted instance + host header m_deletion (Gen.add_deletion_children) ; wall opening cut still needs Revit regeneration (touch) - check how our rvt_geometry shows it.
4. copy of instances with child elements (Facades 2024): clone children too (idmap in rep_many) and fix the header lists.
5. new views/sheets/viewports (writer templates ViewTpl/SheetTpl/VportTpl exist in write-lab: port to real projects, insert in LAST partition).
6. elements without parameter set objects: allocate a pooled set (pointer table) to add Mark/Comments to walls/columns.
7. rooms, dimensions, tags: dimension/tag creation need reference rewiring; start with copying a tag/dimension to another host.
8. other years: 2025/2023 oracle ports are parked in write-lab; 2017-2022 files only through the 2024/2026 upgrade path.
