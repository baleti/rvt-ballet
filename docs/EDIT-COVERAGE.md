# Edit coverage (rvt-ballet SAVE)

Ops wired in the viewer (`rvtballet/edit.py`, `POST /api/m/{mid}/edit`): **set_string** only, on four validated fields. Everything else is refused with HTTP 400 `edit_error` ("unsupported edit op", "field ... is not writable").

| op | status | writer backend | note |
|---|---|---|---|
| set_string ParamValueAString.m_value | wired, verified (offline, element-level) | wledit.Editor.set_string | isolated: MaterialElem edit passes savegate verify with 0 undeclared differences |
| set_string DatumPlane.m_text (level/grid name) | wired, **refused by verify** | same | changes 31 dependent elements (derived Level value); needs dependents in the manifest (NEEDS-FROM-WRITER.md) |
| set_string DBView.m_viewName, SymbolInfo.m_name | wired, not yet verify-tested in the viewer | same | validated in write-lab (e3/e4) |
| set_int / number parameter | not available | none | NEEDS-FROM-WRITER.md |
| delete element | not wired | wledit.Editor.delete | write-lab validated 2020/2024/2026 audit mode; dependents unresolved |
| clone / add element | not wired | wledit.Editor.clone | |
| move element | not wired | writer scene specs only (column move) | no in-place move on a loaded file |
| Revit VM open of any edited output | not done | write-lab harness (item 11) | |

Measured by `tools/edit_coverage.py` on the synthetic 2024 scene `2024_writer_cols2.rte` (5650 elements, 230 classes; counts = elements whose record carries the field; totals: ParamValueAString 204, DatumPlane.m_text 6, DBView.m_viewName 40, SymbolInfo.m_name 1016; 0 elements not traceable):

| element class | elements | ParamValueAString.m_value | DatumPlane.m_text | DBView.m_viewName | SymbolInfo.m_name | not traceable |
|---|---|---|---|---|---|---|
| GStyleElem | 2024 | 0 | 0 | 0 | 0 | 0 |
| CategoryElem | 614 | 0 | 0 | 0 | 0 | 0 |
| FontElem | 401 | 0 | 0 | 0 | 0 | 0 |
| ParamElemFamily | 195 | 0 | 0 | 0 | 0 | 0 |
| FamSymSurrogate | 153 | 0 | 0 | 0 | 0 | 0 |
| FamilySymbol | 150 | 24 | 0 | 0 | 150 | 0 |
| HVACLoadSpaceTypeElem | 125 | 0 | 0 | 0 | 0 | 0 |
| TextNoteAttributes | 107 | 0 | 0 | 0 | 107 | 0 |
| LeaderStyle | 98 | 0 | 0 | 0 | 98 | 0 |
| DBViewType | 93 | 0 | 0 | 0 | 93 | 0 |
| MaterialElem | 91 | 91 | 0 | 0 | 0 | 0 |
| TagNoteAttributes | 89 | 0 | 0 | 0 | 89 | 0 |
| AppearanceAssetElem | 83 | 0 | 0 | 0 | 0 | 0 |
| Family | 81 | 0 | 0 | 0 | 0 | 0 |
| FamilySurrogate | 81 | 0 | 0 | 0 | 0 | 0 |
| LegendComponent | 71 | 0 | 0 | 0 | 0 | 0 |
| FilledRegionAttributes | 70 | 0 | 0 | 0 | 70 | 0 |
| PropertySetElement | 59 | 59 | 0 | 0 | 0 | 0 |
| FillPatternElem | 54 | 0 | 0 | 0 | 0 | 0 |
| DimensionStyle | 37 | 0 | 0 | 0 | 37 | 0 |
| ConceptualConstructionType | 36 | 0 | 0 | 0 | 36 | 0 |
| ParamElemElectricalLoadClassification | 36 | 0 | 0 | 0 | 0 | 0 |
| Viewport | 35 | 0 | 0 | 0 | 0 | 0 |
| DBDrawing | 35 | 0 | 0 | 0 | 0 | 0 |
| SunAndShadowSettings | 34 | 0 | 0 | 0 | 0 | 0 |
| HVACLoadBuildingTypeElem | 33 | 0 | 0 | 0 | 0 | 0 |
| Viewer | 31 | 0 | 0 | 0 | 0 | 0 |
| RbsWireInsulationType | 26 | 0 | 0 | 0 | 26 | 0 |
| HVACLoadScheduleElem | 25 | 0 | 0 | 0 | 0 | 0 |
| BasicWallType | 23 | 0 | 0 | 0 | 23 | 0 |
| DBViewSchedule | 21 | 0 | 0 | 21 | 0 | 0 |
| FamilyInstance | 19 | 3 | 0 | 0 | 0 | 0 |
| SketchPlane | 19 | 0 | 0 | 0 | 0 | 0 |
| LinePatternElem | 19 | 0 | 0 | 0 | 0 | 0 |
| RbsFluidType | 19 | 0 | 0 | 0 | 19 | 0 |
| DivisionRule | 17 | 0 | 0 | 0 | 17 | 0 |
| TilePatternType | 17 | 0 | 0 | 0 | 17 | 0 |
| AllPlanTopologies | 15 | 0 | 0 | 0 | 0 | 0 |
| SketchGrid | 13 | 0 | 0 | 0 | 0 | 0 |
| SpotElevationStyle | 12 | 0 | 0 | 0 | 12 | 0 |
| ExtentElem | 12 | 0 | 0 | 0 | 0 | 0 |
| SunAnnotationElem | 12 | 0 | 0 | 0 | 0 | 0 |
| PipeSegment | 12 | 0 | 0 | 0 | 0 | 0 |
| SectionAttributes | 11 | 0 | 0 | 0 | 11 | 0 |
| RbsPipingSystemType | 11 | 0 | 0 | 0 | 11 | 0 |
| DBViewPlan | 10 | 0 | 0 | 10 | 0 | 0 |
| BrowserOrganization | 10 | 0 | 0 | 0 | 10 | 0 |
| InteriorElevAttributes | 10 | 0 | 0 | 0 | 10 | 0 |
| RbsPipeScheduleType | 10 | 0 | 0 | 0 | 10 | 0 |
| ConceptualSurfaceType | 10 | 0 | 0 | 0 | 0 | 0 |
| CalloutTag | 9 | 0 | 0 | 0 | 9 | 0 |
| PenWidthTableElem | 9 | 0 | 0 | 0 | 0 | 0 |
| AreaTypeElem | 8 | 0 | 0 | 0 | 0 | 0 |
| PhaseFilterElem | 8 | 0 | 0 | 0 | 0 | 0 |
| LoadNatureElem | 8 | 8 | 0 | 0 | 0 | 0 |
| LoadCaseElem | 8 | 8 | 0 | 0 | 0 | 0 |
| ColorFillSchema | 8 | 0 | 0 | 0 | 0 | 0 |
| RbsPipeConnectionType | 8 | 0 | 0 | 0 | 8 | 0 |
| FloorAttributes | 7 | 0 | 0 | 0 | 7 | 0 |
| Level | 6 | 0 | 6 | 0 | 0 | 0 |
| SysMullionFamSym | 6 | 0 | 0 | 0 | 6 | 0 |
| DBViewSection | 6 | 0 | 0 | 6 | 0 | 0 |
| RoofAttributes | 6 | 0 | 0 | 0 | 6 | 0 |
| ElectricalLoadClassification | 6 | 0 | 0 | 0 | 0 | 0 |
| ConduitStandardType | 6 | 0 | 0 | 0 | 6 | 0 |
| SWall | 5 | 0 | 0 | 0 | 0 | 0 |
| CurveElem | 5 | 0 | 0 | 0 | 0 | 0 |
| StairsType | 5 | 4 | 0 | 0 | 5 | 0 |
| ProjectPhase | 5 | 0 | 0 | 0 | 0 | 0 |
| RbsPipeMaterialType | 5 | 0 | 0 | 0 | 5 | 0 |
| StructConnectionType | 5 | 0 | 0 | 0 | 5 | 0 |
| ElectricalDemandFactorDefinition | 5 | 0 | 0 | 0 | 0 | 0 |
| PanelScheduleTemplate | 5 | 0 | 0 | 0 | 0 | 0 |
| LinearDimString | 4 | 0 | 0 | 0 | 0 | 0 |
| InteriorElev | 4 | 0 | 0 | 0 | 0 | 0 |
| InteriorElevArrow | 4 | 0 | 0 | 0 | 0 | 0 |
| SysPanelFamSym | 4 | 2 | 0 | 0 | 4 | 0 |
| CompoundCeilingType | 4 | 0 | 0 | 0 | 4 | 0 |
| RbsCableTrayType | 4 | 0 | 0 | 0 | 4 | 0 |
| StairsRunType | 4 | 0 | 0 | 0 | 4 | 0 |
| ParamElemExternal | 4 | 0 | 0 | 0 | 0 | 0 |
| StairsRailingAttr | 4 | 0 | 0 | 0 | 4 | 0 |
| StairsAttributes | 4 | 0 | 0 | 0 | 4 | 0 |
| RbsWireMaterialType | 4 | 0 | 0 | 0 | 4 | 0 |
| ImageSymbol | 3 | 0 | 0 | 0 | 3 | 0 |
| ImageHolder | 3 | 0 | 0 | 0 | 3 | 0 |
| NumberingSchema | 3 | 0 | 0 | 0 | 0 | 0 |
| AbsDuctType | 3 | 0 | 0 | 0 | 3 | 0 |
| StairsLandingType | 3 | 0 | 0 | 0 | 3 | 0 |
| ViewportAttributes | 3 | 0 | 0 | 0 | 3 | 0 |
| NewCurtainWallType | 3 | 0 | 0 | 0 | 3 | 0 |
| GridAttributes | 3 | 0 | 0 | 0 | 3 | 0 |
| RepeatingDetailAttributes | 3 | 0 | 0 | 0 | 3 | 0 |
| RbsWireTemperatureRatingType | 3 | 0 | 0 | 0 | 3 | 0 |
| RbsHvacSystemType | 3 | 0 | 0 | 0 | 3 | 0 |
| TopRailType | 3 | 0 | 0 | 0 | 3 | 0 |
| AreaMeasureElem | 2 | 0 | 0 | 0 | 0 | 0 |
| AreaSchemePlanTopologies | 2 | 0 | 0 | 0 | 0 | 0 |
| BasePoint | 2 | 0 | 0 | 0 | 0 | 0 |
| RevisionNumberingSequence | 2 | 0 | 0 | 0 | 0 | 0 |
| GeoLocation | 2 | 0 | 0 | 0 | 0 | 0 |
| GeoSite | 2 | 0 | 0 | 0 | 2 | 0 |
| AbsFlexDuctType | 2 | 0 | 0 | 0 | 2 | 0 |
| RbsConduitType | 2 | 0 | 0 | 0 | 2 | 0 |
| CorniceAttr | 2 | 0 | 0 | 0 | 2 | 0 |
| ContourSpacingElem | 2 | 0 | 0 | 0 | 0 | 0 |
| ContFootingType | 2 | 2 | 0 | 0 | 2 | 0 |
| WorksharingViewModeSettings | 2 | 0 | 0 | 0 | 0 | 0 |
| ComponentRepeaterSlotSpecialType | 2 | 0 | 0 | 0 | 2 | 0 |
| HandRailType | 2 | 0 | 0 | 0 | 2 | 0 |
| CutMarkType | 2 | 0 | 0 | 0 | 2 | 0 |
| StairsPathType | 2 | 0 | 0 | 0 | 2 | 0 |
| StairsSupportType | 2 | 0 | 0 | 0 | 2 | 0 |
| ModelGraphicsStyle | 2 | 0 | 0 | 0 | 0 | 0 |
| AutoJoinTracker | 1 | 0 | 0 | 0 | 0 | 0 |
| GCSTracker | 1 | 0 | 0 | 0 | 0 | 0 |
| VarSketch | 1 | 0 | 0 | 0 | 0 | 0 |
| Floor | 1 | 0 | 0 | 0 | 0 | 0 |
| RoomElem | 1 | 1 | 0 | 0 | 0 | 0 |
| LevelRoomPlan | 1 | 0 | 0 | 0 | 0 | 0 |
| RoomTag | 1 | 0 | 0 | 0 | 0 | 0 |
| TextNote | 1 | 0 | 0 | 0 | 0 | 0 |
| PostedWarningElem | 1 | 0 | 0 | 0 | 0 | 0 |
| KeynoteTable | 1 | 0 | 0 | 0 | 0 | 0 |
| AssemblyCodeTable | 1 | 0 | 0 | 0 | 0 | 0 |
| DBViewProject | 1 | 0 | 0 | 1 | 0 | 0 |
| RbsDbViewSystemNavigator | 1 | 0 | 0 | 1 | 0 | 0 |
| CoordinateSystemDisplayElem | 1 | 0 | 0 | 0 | 0 | 0 |
| DBView3d | 1 | 0 | 0 | 1 | 0 | 0 |
| MEPSystemTracker | 1 | 0 | 0 | 0 | 0 | 0 |
| ViewReferencing | 1 | 0 | 0 | 0 | 0 | 0 |
| FabricationServiceSettings | 1 | 0 | 0 | 0 | 0 | 0 |
| ToposolidType | 1 | 0 | 0 | 0 | 1 | 0 |
| ScheduleInstanceBaseOnSheetsTracker | 1 | 0 | 0 | 0 | 0 | 0 |
| RebarBendingDetailType | 1 | 0 | 0 | 0 | 1 | 0 |
| SSEPointVisibilitySettings | 1 | 0 | 0 | 0 | 0 | 0 |
| GraphicsCache | 1 | 0 | 0 | 0 | 0 | 0 |
| AnalyticalToPhysicalRelationManager | 1 | 0 | 0 | 0 | 0 | 0 |
| AllProjectRevisions | 1 | 0 | 0 | 0 | 0 | 0 |
| MEPHiddenLineSettingsElem | 1 | 0 | 0 | 0 | 0 | 0 |
| MultipleValuesIndicationSettings | 1 | 0 | 0 | 0 | 0 | 0 |
| CircuitNamingTypeSetting | 1 | 0 | 0 | 0 | 0 | 0 |
| ForgeConnectionTracker | 1 | 0 | 0 | 0 | 0 | 0 |
| MEPSystemZoneType | 1 | 0 | 0 | 0 | 1 | 0 |
| RouteAnalysisSettings | 1 | 0 | 0 | 0 | 0 | 0 |
| MechanicalEquipmentSetType | 1 | 0 | 0 | 0 | 1 | 0 |
| MEPAnalyticalConnectionElementType | 1 | 0 | 0 | 0 | 1 | 0 |
| MEPNetworkTracker | 1 | 0 | 0 | 0 | 0 | 0 |
| StructuralConnectionSettings | 1 | 0 | 0 | 0 | 0 | 0 |
| ZoneElement | 1 | 0 | 0 | 0 | 0 | 0 |
| EnergyDataSettings | 1 | 0 | 0 | 0 | 0 | 0 |
| FabricationSettingsElement | 1 | 0 | 0 | 0 | 0 | 0 |
| LayoutNodesTracker | 1 | 0 | 0 | 0 | 0 | 0 |
| MEPComponentTracker | 1 | 0 | 0 | 0 | 0 | 0 |
| FabricationSettings | 1 | 0 | 0 | 0 | 0 | 0 |
| DefaultDivideSettings | 1 | 0 | 0 | 0 | 0 | 0 |
| BuildingPadType | 1 | 0 | 0 | 0 | 1 | 0 |
| RoofSoffitType | 1 | 0 | 0 | 0 | 1 | 0 |
| RbsPipeType | 1 | 0 | 0 | 0 | 1 | 0 |
| RbsFlexPipeType | 1 | 0 | 0 | 0 | 1 | 0 |
| KeynoteTagsOnSheetsTracker | 1 | 0 | 0 | 0 | 0 | 0 |
| RevisionCloudsOnSheetsTracker | 1 | 0 | 0 | 0 | 0 | 0 |
| ProjectInfo | 1 | 1 | 0 | 0 | 0 | 0 |
| AllProjectPhases | 1 | 0 | 0 | 0 | 0 | 0 |
| ColorFillSymbol | 1 | 0 | 0 | 0 | 1 | 0 |
| LevelAttributes | 1 | 0 | 0 | 0 | 1 | 0 |
| CurtainRoofAttributes | 1 | 0 | 0 | 0 | 1 | 0 |
| RampAttributes | 1 | 0 | 0 | 0 | 1 | 0 |
| RevealAttr | 1 | 0 | 0 | 0 | 1 | 0 |
| Text3dAttrSymbol | 1 | 0 | 0 | 0 | 1 | 0 |
| TrueNorth | 1 | 0 | 0 | 0 | 0 | 0 |
| DaylightSourceIdSet | 1 | 0 | 0 | 0 | 0 | 0 |
| UnitsElem | 1 | 0 | 0 | 0 | 0 | 0 |
| FasciaAttr | 1 | 0 | 0 | 0 | 1 | 0 |
| GutterAttr | 1 | 0 | 0 | 0 | 1 | 0 |
| EdgeSlabAttr | 1 | 0 | 0 | 0 | 1 | 0 |
| PrintSettings | 1 | 0 | 0 | 0 | 0 | 0 |
| ContourLabelingAttributes | 1 | 0 | 0 | 0 | 1 | 0 |
| PropertyAttr | 1 | 0 | 0 | 0 | 1 | 0 |
| ParamElemProject | 1 | 0 | 0 | 0 | 0 | 0 |
| ParamBinding | 1 | 0 | 0 | 0 | 0 | 0 |
| ExternalParamLock | 1 | 0 | 0 | 0 | 0 | 0 |
| RevisionCloudAttr | 1 | 0 | 0 | 0 | 1 | 0 |
| ProjectRevision | 1 | 0 | 0 | 0 | 0 | 0 |
| CurtaSystemAttr | 1 | 0 | 0 | 0 | 1 | 0 |
| StackedWallType | 1 | 0 | 0 | 0 | 1 | 0 |
| StructSettingsElem | 1 | 0 | 0 | 0 | 0 | 0 |
| RbsWireType | 1 | 0 | 0 | 0 | 1 | 0 |
| RbsVoltageType | 1 | 0 | 0 | 0 | 1 | 0 |
| RbsDistributionSysType | 1 | 0 | 0 | 0 | 1 | 0 |
| AreaReportSettingsElem | 1 | 0 | 0 | 0 | 0 | 0 |
| AreaSettingsElem | 1 | 0 | 0 | 0 | 0 | 0 |
| ReactionsUpToDateElem | 1 | 0 | 0 | 0 | 0 | 0 |
| KeynotingSystem | 1 | 0 | 0 | 0 | 0 | 0 |
| CoverType | 1 | 0 | 0 | 0 | 1 | 0 |
| ReferenceViewerAttributes | 1 | 0 | 0 | 0 | 1 | 0 |
| ConstructionSetProject | 1 | 0 | 0 | 0 | 1 | 0 |
| ConstructionSet | 1 | 0 | 0 | 0 | 1 | 0 |
| WallJoinDefaultSetting | 1 | 0 | 0 | 0 | 0 | 0 |
| RbsDuctSizesElem | 1 | 0 | 0 | 0 | 0 | 0 |
| RbsDuctSettingsElem | 1 | 0 | 0 | 0 | 0 | 0 |
| RbsPipeSettingsElem | 1 | 0 | 0 | 0 | 0 | 0 |
| RbsWireSettingsElem | 1 | 0 | 0 | 0 | 0 | 0 |
| RbsPipeSizesElem | 1 | 0 | 0 | 0 | 0 | 0 |
| RbsWireSizesElem | 1 | 0 | 0 | 0 | 0 | 0 |
| Dwg2dExportUserSettingsData | 1 | 0 | 0 | 0 | 0 | 0 |
| AutoCamSettingsElem | 1 | 0 | 0 | 0 | 0 | 0 |
| HalftoneUnderlaySettings | 1 | 0 | 0 | 0 | 0 | 0 |
| ActiveGeoLocationTrackingElement | 1 | 0 | 0 | 0 | 0 | 0 |
| WorksetVisibilitySettingsElem | 1 | 0 | 0 | 0 | 0 | 0 |
| ConduitSizesElem | 1 | 0 | 0 | 0 | 0 | 0 |
| CableTraySizesElem | 1 | 0 | 0 | 0 | 0 | 0 |
| CableTraySettingsElem | 1 | 0 | 0 | 0 | 0 | 0 |
| ConduitSettingsElem | 1 | 0 | 0 | 0 | 0 | 0 |
| ProjectCopySettingsElem | 1 | 0 | 0 | 0 | 0 | 0 |
| ParameterFilterElement | 1 | 0 | 0 | 0 | 0 | 0 |
| ReconcileBrowserSettingsElem | 1 | 0 | 0 | 0 | 0 | 0 |
| ElectricalSetting | 1 | 0 | 0 | 0 | 0 | 0 |
| ListConceptualSurfaceTypes | 1 | 0 | 0 | 0 | 0 | 0 |
| AssemblyTracker | 1 | 0 | 0 | 0 | 0 | 0 |
| HubsTracker | 1 | 0 | 0 | 0 | 0 | 0 |
| RvtLinkInstanceAppearanceParentElem | 1 | 0 | 0 | 0 | 0 | 0 |
| SketchGridAppearanceParentElem | 1 | 0 | 0 | 0 | 0 | 0 |
| InitialViewSettings | 1 | 0 | 0 | 0 | 0 | 0 |
| LightSchemeElement | 1 | 0 | 0 | 0 | 0 | 0 |
| AnalyticalLinkType | 1 | 0 | 0 | 0 | 1 | 0 |
| ReinforcementSettings | 1 | 0 | 0 | 0 | 0 | 0 |
| PropertySetLibrary | 1 | 1 | 0 | 0 | 0 | 0 |
| ZoneScheme | 1 | 0 | 0 | 0 | 0 | 0 |
| JoistSystemAttr | 1 | 0 | 0 | 0 | 1 | 0 |

5650 elements, 230 classes, 194 s

## set_text (TextNote content), added 2026-12-04

Opt-in: `RVTBALLET_ENABLE_TEXTCONTENT=1`. Op `{"op": "set_text", "eid": <TextNote id>, "value": "<text>"}`; several set_text ops (and a move of the same note) can share one save, the last value per note wins, and a delete of the same element collapses to the delete.

Scope and refusals (clean `edit_error`, nothing written):
- Plain notes only: exactly one `\fsN` run and one paragraph in the stored RTF. Formatted or multi-paragraph notes are refused (on the Autodesk 2025 Snowdon Structural sample 17 of 21 notes are accepted, 4 refused as multi-paragraph).
- Text must be non-empty, at most 4096 characters (verified up to 4004), free of control characters and encodable in cp1252; `\`, `{` and `}` are escaped; a value equal to the current text is refused.
- Years: the save is verified for Revit 2024, 2025 and 2026 only. 2020 to 2023 are refused at save with `unsupported_version` (the file is not touched).
- Workshared files, groups and files changed on disk are refused by the common save guard.

Evidence (Autodesk Snowdon Structural samples, in-place save, restore byte-identical, offline Revit VM judge: opens clean, text readback exactly equals the input, only the edited ids differ): plain text 2024/2025/2026; backslash, braces and cp1252 characters; 4000-character value with leading and trailing spaces; two notes in one save; text plus a +1 ft move of the same note (location equals a Revit-made twin). Gate negative test: a valid output is accepted, then 17 tampered variants (bit flips, truncation, append, zeroed block, undeclared and wrong-id manifests) plus 10 header flips are all refused with the original byte-identical (`tests/test_gate_negative_set_text.py`).
