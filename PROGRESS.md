# rvt-sheets progress log
## 2026-10-12
- Stage 0: repo, DESIGN.md, HOOKS.md. Oracle jobs written (oracle/viewdump.cs, viewexport.cs, format in oracle/VIEWDUMP_FORMAT.md), request filed in ~/rvt-research/NEEDS-FROM-ORACLE.md (+ message to session 181).
- First record findings (2020 rst_basic): sheet viewports = Viewport records owned by the sheet (m_ownerDBViewId), m_offset/m_scale/m_dbViewId; ScheduleInstance on sheets; DBViewPlan carries view range, crop (Viewer.m_boundedSpace), category/filter/element overrides.
- rvtsheets/data/category_types.json: built-in category id -> CategoryType (Model/Annotation/AnalyticalModel/Internal), taken from the Revit oracle CAT rows (Revit API enumeration data, like the reader's category_names.json); regenerate from gt_views/*.views.
