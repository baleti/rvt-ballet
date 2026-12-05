# Sheet PDF fidelity against Revit's own PDF (method and public baselines)

Goal: our `rvt-sheets` PDF prints the same as Revit's export. A sheet counts as identical only with ink precision and recall both >= 0.99 at 150 dpi, tolerance 0.25 mm, every Revit word present at the right place with no extras, page size and colours equal.

## Metric
`tools/pdf_strict.py OURS.pdf REVIT.pdf` prints `P R words_hit words_revit words_ours page sizes`.
- ink mask = grey < 200 at 150 dpi; precision = our ink within 1 px (0.17 mm, 0.25 mm rounded) of Revit ink, recall the reverse.
- word hit = same text with centre within 2.8 pt of Revit's word centre.
- Both numbers are thresholded: anti-alias phase of thin lines flips single pixels; compare mean RGB error of a region (`abs(A-B).mean()` over a cropped pixmap) when judging colours.

## Public baselines (Autodesk samples, Revit PDFs in `~/rvt-research/gt_views/2020_pdf/`)
| sheet | P | R | words |
|---|---|---|---|
| Commercial A-00 cover | .923 | .971 | 635/686 |
| Commercial A-04 details | .944 | .970 | 432/435 |
| Residential A-1 cover | .915 | .956 | 98/107 |
(not yet identical; remaining: 3D view brightness/texture, sign colours, glass, print-time stamp words, hatch detail.)
Render: `RVT_BROWSER=<chromium> rvt-sheets pdf FILE OUT.pdf "A - 04"`.

## Recipes that found real causes
1. **Words first.** List Revit words with no nearby same text in ours; look at the dx/dy pattern. A constant dx = a margin; dy growing down a table = line pitch (schedule wrapped-line pitch 1.15 em, not 1.22); missing words = wrong value (door H/W from the symbol tight box) or wrong wrapping (lengths never wrap).
2. **Region cross-correlation.** Render both pages at 300 dpi, cut a region, `np.roll` Revit over +-8 px and keep the best overlap. Then scan one parameter (e.g. schedule cell margin) and minimise extra/missing ink in the region. Cell margin = 0.32 em.
3. **Colours by category.** Recolour categories in the shaded collection (`shaded3d.collect` result `C[K==cat]`) and look at the picture to learn which element a surface is; sample Revit pixels at the same spot.
4. **Lighting fit.** `RVT_SHADE_DEBUG=normal|flat|mask` renders normals / base colours / triangle mask; shade = Revit pixel / base colour; fit `a + b clip(n.L)^e` with L in camera axes. Revit's shaded 3D light is fixed to the camera (upper left, in the image plane), shade = .37 + 1.05 (n.L)^1.25. Plan facets are not fitted yet.
5. **Material sources.** A mesh without per-face materials keeps its material in `m_materialId` (text) or the Material instance parameter (site surfaces); terrain prints at material x ~1.43.

## Public oracle over every sample file (2020-2026)
- Revit exports every sheet of the 21 public sample files: one PDF per sheet (2022+) or a 150 dpi PNG (2020/2021, no PDF API), plus a
  sheets.json listing (viewports, schedules, panel schedules). `tools/sheet_oracle_compare.py ORACLE_DIR FILE.rvt [--only S1,S2]` renders and
  scores every sheet; `tools/sheet_oracle_table.py CMP_DIR --md NOTES.md --ledger L.jsonl --label TEXT` writes the table (text after a
  `<!-- notes -->` line in NOTES.md is kept). closeness = 100 x min(P, R, words hit / Revit words); 195 sheets.
- Recipes added with it:
  6. **Vector rulers.** Horizontal / vertical lines from `page.get_drawings()` of both PDFs give exact row and frame positions; their
     differences (one constant, or k x a step per segment) name the rule (a schedule's title row adds 13 pt per segment).
  7. **Stored order before guessed order.** When Revit's row order is neither by name nor by id, look for an id array on the view itself
     (panel schedules: `m_elemArrLoadClassifications`).
  8. **Release-specific exporter behaviour.** The same file exported by two Revit years can differ (2022 PDFs draw every segment of a
     graphical column schedule, 2023 PDFs only the placed rows); gate such rules on the file's year (BasicFileInfo).

## Pitfalls
- A Revit PDF is only a valid oracle for the model state it was printed from. The projectQ copy (14 Nov 19:18) predates the PDFs (20:44): viewports, grids, sections, levels and the active design option changed; judging the renderer on those sheets is meaningless until both come from one save.
- Never `pgrep -f script` inside an ssh wait loop (matches itself).
- Debug switches are environment variables (`RVT_SCHED_LINEK`, `RVT_SCHED_PADEM`, `RVT_CAMLIGHT`, `RVT_SKY_K`, `RVT_PLAN_GAIN`, `RVT_SITE_MATK`, ...); defaults are the calibrated values.
