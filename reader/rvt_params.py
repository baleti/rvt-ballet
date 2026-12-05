#!/usr/bin/env python3
"""Per-element parameter dump from a Revit file, no Revit/vendor SDK: stored values (schema-driven), learned field->parameter mapping,
family parameters by caption, geometry-derived values (curve length, MEP elevations/areas, elevation from level), UniqueId and IfcGUID.
usage: rvt_params.py FILE [--json OUT]    (prints a summary; --json writes {id: {...}})"""
import sys, os, json, math, collections, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); os.environ.setdefault('RVT_GEOM', '1')
import rvt_entities as E, rvt_map2 as M, rvt_famparams as F, rvt_geom as Gm, rvt_uid, ifcguid, rvt_ifc

HERE = os.path.dirname(os.path.abspath(__file__))
MAPPING = json.load(open(os.path.join(HERE, 'map3_train.json')))['mapping']
PNAMES = json.load(open(os.path.join(HERE, 'param_names.json')))
_ENUM_FN = os.environ.get('RVT_ENUM_FILE') or os.path.join(HERE, 'enum_rules.json')
_ENUM_DENY = {('FamilySymbol', '-1154652')}      # End Treatment 1 = const ElementId 358356 (128/128 in training): per-file id; a blanket skip of all 26 positive ElementId constants lost 346 right values in 2021 rst_basic (Rebar Shape 1372482, DPart covers 99880 transfer there)
ENUM = json.load(open(_ENUM_FN)) if os.path.exists(_ENUM_FN) and not os.environ.get('RVT_NOENUM') else {}     # learn_enum.py: value = table[stored enum field] / per-class constants

_VIEWCAT = {'DBViewSchedule': -2000573, 'DBViewProject': -1, 'RbsDbViewSystemNavigator': -1, 'DBViewPlan': -2000279, 'DBViewAnonDrafting': -2000279, 'DBViewRendering': -2000279, 'DBViewDrafting': -2003100}
_CATFIX = {'PropertySetElement': -1, 'InteriorElevArrow': -2000279, 'Viewer3d': -2000279, 'Section': -2000279, 'GStyleElem': -1}      # Section (view mark element): Revit Category = Views in 20/20 (2021 rst_basic 8, 2024 6, 2026 6)

def _cast(stg, v):
    try:
        if stg in ('Integer', 'ElementId'): return int(v)
        if stg == 'Double': return float(v)
    except (TypeError, ValueError): return None
    return v

def _sid(v):
    v = int(v); return v - (1 << 64) if v >= 1 << 63 else (v - (1 << 32) if 1 << 31 <= v < 1 << 32 else v)

def stored_params(f, by_name=False):
    """values stored in the element's own parameter sets (m_pParamValueSetDouble/Int/AString/ElementId), keyed by built-in/shared parameter id
    (signed) or, with by_name, by Revit's parameter name (param_names.json); ElementId values are signed ids"""
    out = {}
    sets = [(k, F.S_(f, k, 'm_paramSet')) for k in ('m_pParamValueSetDouble', 'm_pParamValueSetInt', 'm_pParamValueSetAString', 'm_pParamValueSetElementId')]
    sets += [(k, F.S_(f, 'm_oParamSet', k, 'm_paramSet')) for k in ('m_pDoubleParams', 'm_pIntParams', 'm_pAStringParams', 'm_pElementIdParams')]      # PropertySetElement (structural / thermal assets) keeps its values in m_oParamSet
    for k, ps in sets:
        if not isinstance(ps, list): continue
        for e in ps:
            if not isinstance(e, dict) or e.get('m_paramId') is None: continue
            pid = _sid(e['m_paramId']); v = e.get('m_value')
            if isinstance(v, dict): v = v.get('m_id', v)
            if 'ElementId' in k and v is not None:
                try: v = _sid(v)
                except Exception: pass
            if by_name:
                nm = PNAMES.get(str(pid))
                if nm is None: continue
                if nm in ('Bold', 'Italic', 'Underline') and isinstance(v, float) and v == int(v): v = int(v)      # text-style flags are Integer parameters in Revit; stored as a double they scored wrong (SpotElevationStyle 42 values, 2026 Structural)
                out[nm] = v
            else: out[pid] = v
    return out

def symbol_params(path, symbol_id, _depth=0):
    """type parameters of a FamilySymbol / element type: {param id: value} from its stored sets plus the family parameters by caption (rvt_famparams)"""
    import rvt_xcache; x = rvt_xcache.get_x_ro(path); r = None
    for (eid, c), rr in x['recs'].items():
        if eid == int(symbol_id): r = rr; break
    if r is None: return {}
    out = stored_params(r['fields'])
    cap = F.captions(x['recs'])
    for k, (v0, vi, vs, ve) in F.named_values({}, cap, r['fields']).items():
        if ve is not None and int(ve) not in (0xFFFFFFFF, 0xFFFFFFFFFFFFFFFF): v = _sid(ve)          # ElementId parameter (e.g. Glass Pane Material)
        elif vs: v = vs
        elif vi is not None and not v0: v = vi
        else: v = v0
        out.setdefault(k, v)
    for p_ in (F.S_(r['fields'], 'm_pParams', 'm_params') or []):          # built-in type values stored next to the family parameters, keyed by the unsigned negative built-in id (Width, Height, Assembly Code, ...)
        try: bid_ = _sid(p_['m_paramId'])
        except Exception: continue
        if bid_ < -1000 and isinstance(p_.get('m_value'), float):
            v_ = p_['m_str'] if p_.get('m_str') else p_['m_value']
            out.setdefault(bid_, v_)
            if PNAMES.get(str(bid_)): out.setdefault(PNAMES[str(bid_)], v_)
    # derived symbols (per-host variants of a type, e.g. a window symbol cut for one wall) carry m_masterId = the user-visible type: its values apply
    mid = r['fields'].get('m_masterId')
    if mid is not None and int(mid) not in (0xFFFFFFFF, 0xFFFFFFFFFFFFFFFF) and int(mid) != int(symbol_id) and _depth < 3:
        for k, v in symbol_params(path, int(mid), _depth + 1).items(): out.setdefault(k, v)
    return out

_CCN = None
# Formats/Latest class count per Revit release (identical for every corpus file of a year, 78 files 2017-2026); independent of BasicFileInfo
_CLS_YEAR = {3879: '2017', 4024: '2018', 4098: '2019', 4164: '2020', 4168: '2021', 4307: '2022', 4418: '2023', 4492: '2024', 4600: '2025', 4690: '2026'}
_YEAR_CACHE = {}
def _file_year(path):
    """year from BasicFileInfo, cross-checked against the Formats/Latest class count; on disagreement the schema-derived year wins (a damaged BasicFileInfo must not select another year's tables)"""
    if path in _YEAR_CACHE: return _YEAR_CACHE[path]
    y = None
    try:
        import olefile
        o = olefile.OleFileIO(path)
        m = re.search(r'20\d\d', o.openstream('BasicFileInfo').read().decode('utf-16le', 'replace'))
        y = m.group(0) if m else None
        try:
            import rvt_scan as _S
            n = len(_S.fp.parse(_S.inflate_stream(o.openstream('Formats/Latest').read())[1])[0]); ys = _CLS_YEAR.get(n)
            if ys and y != ys:
                sys.stderr.write('rvt_params: BasicFileInfo year %s disagrees with the schema (%s); using %s\n' % (y, ys, ys)); y = ys
        except Exception: pass
    except Exception: y = None
    _YEAR_CACHE[path] = y
    return y

def _conceptual_name(path, enum, subcat):
    """ConceptualConstructionType names are built-in strings selected by (enum, mass sub-category): conceptual_construction_names.json (learned from the corpus, one table per Revit year: 2025+ spell the dash as a hyphen)"""
    global _CCN
    if _CCN is None:
        try: _CCN = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'conceptual_construction_names.json')))
        except Exception: _CCN = {}
    y = _file_year(path); t = _CCN.get(y) or _CCN.get('2020') or {}
    return t.get('%s|%d' % (enum, subcat & 0xFFFFFFFF))

_TYPEID_FIELD = {'WallSweep': 'm_typeId', 'SweepHost': 'm_typeId', 'StairsSupport': 'm_typeId', 'StairsPathElement': 'm_typeId', 'ProfileRoof': 'm_roofAttributesId', 'ArcWall': 'm_WallAttributesId', 'DBViewHVACLoadsReport': 'm_dbViewTypeId'}


STORED = {}   # element id -> parameter names that came from stored parameter sets in the last params() call (provenance)


def params(path, geom=None):
    """geom=True (or env RVT_PARAMS_GEOM=1): also geometry-derived Volume/Area/Length/Width/Height of family instances from the decoded solids
    (rvt_geomparams; meshes every family instance: minutes on large files)"""
    if geom is None: geom = bool(os.environ.get('RVT_PARAMS_GEOM'))
    STORED.clear()
    import rvt_xcache; x = rvt_xcache.get_x_ro(path); recs = {}
    for (eid, c), r in x['recs'].items(): recs.setdefault(eid, r)
    hdr = {eid: {'fields': f} for eid, f in x['eh'].items()}
    src = M.Src(recs, hdr); cap = F.captions(x['recs'])
    lv = {}
    for (eid, c), r in x['recs'].items():
        if c == 'Level':
            o = E.S_(r['fields'], 'm_pSurface', 'm_origin')
            if o: lv[eid] = o[2]
    uid = rvt_uid.unique_ids(path)
    try: _yr_ = int(_file_year(path))
    except Exception: _yr_ = 0
    _CUR_YR[0] = _yr_
    st = rvt_ifc.stored({e: [r] for e, r in recs.items()})
    import rvt_scan as S; own = S.owners(path); out = {}; refelev_ = {}
    for eid, r in recs.items():
        c = r['class']; f = r['fields']; d = {}
        for pid, cands in MAPPING.get(c, {}).items():
            nm = PNAMES.get(pid) if pid != 'NAME' else 'Name'
            if nm is None: continue
            if c == 'FamilyInstance' and nm in ('Start Level Offset', 'End Level Offset') and not os.environ.get('RVT_OLDLEVOFF'): d[nm] = 0.0; continue          # default 0 (the member-line derivation in rvt_geom.fam_instance overrides it): Snowdon 2024 Structural Level Offset ok 1832->1872 wrong 52->12, 2021 rst_basic unchanged 734/6; dropping the rule without a default lost 1700 values          # learned sketch-plane correlation (m_vecInPlane[1]) is not the offset (26 wrong in Snowdon 2024 Structural); the member-line derivation in rvt_geom.fam_instance still sets it
            for cd in cands:
                if c == 'Viewport' and nm == 'Parent View' and 'm_parents' in cd.get('path', '') and not os.environ.get('RVT_VPPARENT'): continue     # positional regen-parent slot of the placed view's header: not a dependent-view parent (Independent views got a regen parent id), and it flips when the header of that view becomes decodable after an ADD (savegate P-hash false refusal, c3x-rvtadd 2026-11-13)
                if 'm_pParamValueSet' in cd.get('path', '') or 'm_pParams.obj.m_params[' in cd.get('path', ''):                # positional slots of the stored parameter sets shift per element: use a slot only when it holds this parameter (same id or same name)
                    if pid == 'NAME' or not cd['path'].endswith('.m_value'): continue
                    sp_ = M.resolve(src, eid, cd.get('via', ''), cd['path'][:-len('.m_value')] + '.m_paramId')
                    if sp_ is None: continue
                    sp_ = _sid(sp_)
                    if sp_ != int(pid) and PNAMES.get(str(sp_)) not in (None, nm): continue      # the slot holds another known parameter (rooms: Comments/Floor Finish shift Name/Number)
                if 'default' in cd: d[nm] = cd['default']; break
                v = M.resolve(src, eid, cd.get('via', ''), cd['path'])
                if v is not None and not (isinstance(v, int) and v in M.SENT): d[nm] = v; break
        _sp_ = stored_params(f, by_name=True); d.update(_sp_); STORED[eid] = set(_sp_)   # provenance: names read from stored parameter sets (query layer); everything else is reproduced
        for p_ in (F.S_(f, 'm_pInstParams', 'm_params') or []):          # instance values stored under built-in ids next to the family parameters (Takeoff Length Projection -1114214, Offset ... of duct fittings; rme_basic 2020)
            try: bid_ = _sid(p_['m_paramId'])
            except Exception: continue
            if bid_ < -1000 and PNAMES.get(str(bid_)) and isinstance(p_.get('m_value'), float) and not p_.get('m_str'): d.setdefault(PNAMES[str(bid_)], p_['m_value'])
        sid = F.S_(f, 'm_pInstanceInfo', 'm_symbolId'); sym = recs.get(int(sid), {}).get('fields') if sid is not None else None
        for k, (v0, vi, vs, ve) in F.named_values(f, cap, sym).items():
            if isinstance(v0, (int, float)): d.setdefault(k, float(v0))
        if c in ('RbsPipeCurve', 'RbsDuctCurve', 'RbsConduitCurve', 'CableTray'):
            g_ = Gm.mep_curve(f, c, lv); k_ = g_.pop('_end_k', None); R_ = g_.pop('_end_R', None); d.update(g_)
            if 'System Type' in g_: d.pop('System Type', None); _setp(d, 'System Type', 'ElementId', g_['System Type'])          # beats the learned id-specific slots (stale type ids)
            t_ = d.get('Insulation Thickness', 0.0)                      # no insulation recorded on the run: the insulation surface is the outer surface
            t_ = float(t_) if isinstance(t_, (int, float)) and not isinstance(t_, bool) else None
            if k_ is not None and t_ is not None:                 # insulation surface = outer radius + thickness
                for nm_ in ('Lower End', 'Upper End'):
                    z_ = d[nm_ + ' Centerline Elevation']; d[nm_ + ' Bottom of Insulation Elevation'] = z_ - (R_ + t_) * k_; d[nm_ + ' Top of Insulation Elevation'] = z_ + (R_ + t_) * k_
        elif c == 'PropertySetElement' and isinstance(d.get('Density'), float):
            d['Unit weight'] = d['Density'] * 9.80665 / 0.3048            # structural asset: Revit shows Unit weight = Density x standard gravity (ft/s2); the stored -1140309 value is stale
        elif c == 'MaterialElem':                                      # MaterialElem.m_pMaterial (decoded and validated 530/530 by rvt_materials)
            mt = F.S_(f, 'm_pMaterial') or {}
            for k_, nm_ in (('m_transparency', 'Transparency'), ('m_smoothness', 'Smoothness'), ('m_shininess', 'Shininess')):
                if isinstance(mt.get(k_), (int, float)) and not isinstance(mt.get(k_), bool): d[nm_] = int(round(mt[k_] * 100)) if isinstance(mt[k_], float) else mt[k_]          # floats are stored 0..1, Revit shows percent
            if not os.environ.get('RVT_NOMATSTRUCT') and any((((s_.get('first') or {}).get('m_value') or {}).get('m_guid')) == '2df6c9ede4489e4aabb922c8664c012c' for s_ in ((mt.get('m_assetMap') or {}).get('m_sharedAssetIdMap') or [])):
                for nm_ in ['Unit weight'] + [a_ + ' ' + b_ for a_ in ('Young modulus', 'Poisson ratio', 'Shear modulus', 'Thermal expansion coefficient') for b_ in 'XYZ']:          # materials carrying a structural asset: Revit lists these as 0 (2253 of 2259 in 66 exports; 6 steel-like materials hold real values and keep them)
                    if not any(k2_.split('|')[0] == nm_ for k2_ in d): d[nm_] = 0.0
        elif c == 'Rebar':                                             # m_oInstance: nominal bar length, bar positions, layout (measured: Bar Length / Layout Rule exact, Quantity = positions minus excluded first / last bar)
            oi_ = f.get('m_oInstance'); oi_ = oi_.get('obj', oi_) if isinstance(oi_, dict) else None
            if oi_ and isinstance(oi_.get('m_barLength'), float) and isinstance(oi_.get('m_numberOfBarPositions'), int):
                np_ = oi_['m_numberOfBarPositions']; q_ = np_ - (0 if oi_.get('m_includeFirstBar', 1) else 1) - (0 if oi_.get('m_includeLastBar', 1) else 1)
                ib_ = oi_.get('m_includedBars')                          # 2022+: one flag per bar position; Quantity = the included ones (rst_basic 2022/2023 layout rule 3: 22 positions, 20 included)
                if isinstance(ib_, (bytes, bytearray)) and len(ib_) == np_ and not os.environ.get('RVT_NOINCLBARS'): q_ = sum(1 for b_ in ib_ if b_)
                _setp(d, 'Bar Length', 'Double', oi_['m_barLength']); _setp(d, 'Quantity', 'Integer', q_)
                if isinstance(oi_.get('m_layoutRule'), int): _setp(d, 'Layout Rule', 'Integer', oi_['m_layoutRule'])
                try:                                           # Model Bar Diameter (2022+) = the bar type's diameter
                    bt2_ = recs[int(oi_['m_barTypeId'])]['fields']; bd2_ = bt2_.get('m_barModelDiameter', bt2_.get('m_barDiameter'))
                    if isinstance(bd2_, float): _setp(d, 'Model Bar Diameter', 'Double', bd2_)
                except Exception: pass
                try:                                           # bend diameters: the bar type's standard value, or its stirrup/tie value when the shape's style is 1 (rst_basic 2020: 122 of 122)
                    bt_ = recs[int(oi_['m_barTypeId'])]['fields']; st_ = recs[int(oi_['m_shapeId'])]['fields'].get('m_style')
                    bd_ = bt_.get('m_stirrupTieBendDiam') if st_ == 1 else bt_.get('m_standardBendDiam')
                    if st_ in (0, 1) and not os.environ.get('RVT_NORSTYLE'): _setp(d, 'Style', 'Integer', st_)          # Rebar Style = the shape's m_style (Snowdon 2024: 14 of 14 rebars, 7 were wrong)
                    if isinstance(bd_, float): _setp(d, 'Bend Diameter', 'Double', bd_); _setp(d, 'Standard Bend Diameter', 'Double', bd_)
                except Exception: pass
                _setp(d, 'Spacing', 'Double', oi_['m_maxSpacing'] if oi_.get('m_layoutRule') in (2, 3) and isinstance(oi_.get('m_maxSpacing'), float) else 0.0)
                bl_ = oi_['m_barLength']
                if not bl_ and not os.environ.get('RVT_NOBARGEO'):          # m_barLength 0.0 (Snowdon 2024: 2 rebar sets): straight bars store only their curves; length = sum of the first bar's line segments
                    try:
                        cv_ = [(x_.get('obj') or x_) for x_ in oi_['m_arrBarGeometry'][0]['obj']['m_arrCurves']]
                        if cv_ and all('m_dirVec' in x_ and 'm_radius' not in x_ and len(x_.get('m_endParams') or []) == 2 for x_ in cv_):
                            bl_ = sum(abs(x_['m_endParams'][1] - x_['m_endParams'][0]) for x_ in cv_)
                            for nm_ in ('Bar Length', 'Minimum bar length', 'Maximum bar length'): _setp(d, nm_, 'Double', bl_)
                    except Exception: pass
                rs_ = _rebar_total_rounding(recs)                    # ReinforcementSettings.m_roundingData: total bar length rounded to a step (mm display unit); no cell list = no rounding (rst_basic 2020-2023: 122/122 rebars exact with 10 mm; rst_advanced: unrounded)
                if rs_ and not os.environ.get('RVT_NOREBARROUND'): bl_ = math.floor(bl_ / rs_ + 0.5) * rs_
                _setp(d, 'Total Bar Length', 'Double', q_ * bl_)
        elif c == 'ReferencePoint':                                      # analytical reference points: Associated Level = the level nearest to the point's z, offset = z - level elevation (2023 rst_advanced samples 4/4 exact; unvalidated at scale)
            o_ = F.S_(f, 'm_Trf', 'm_or') or F.S_(f, 'm_ExplicitTrf', 'm_or')
            if isinstance(o_, list) and len(o_) == 3 and lv:
                z_, e_ = min((abs(z_ - o_[2]), (z_, e_)) for e_, z_ in lv.items())[1]          # the NEAREST level (2023 rst_advanced: 471 on-level + 28 points below a level)
                _setp(d, 'Associated Level', 'ElementId', int(e_)); _setp(d, 'Associated Level Offset', 'Double', o_[2] - z_)
        elif c == 'IndependentTag':                                      # Leader Line: a tagged entity with a non-zero elbow / end offset has a leader (2024 Snowdon Structural samples: offsets 0 -> 0, elbow offset set -> 1)
            tc_ = f.get('m_taggedEntitiesCell') or {}; inl_ = 'obj' not in tc_; tc_ = tc_.get('obj') or tc_        # 2024+ stores the cell inline (no handle / obj wrapper)
            te_ = tc_.get('m_taggedEntities')
            if not te_:                                                       # 2025+: the cell list carries m_references (same offsets) and the leader end condition
                for c_ in (((f.get('m_cellList') or {}).get('obj') or {}).get('m_cells') or []):
                    co_ = (c_.get('obj') if isinstance(c_, dict) else None) or {}
                    if isinstance(co_.get('m_references'), list): te_ = co_['m_references']; tc_ = co_; inl_ = True; break
            if isinstance(te_, list) and te_:
                ld_ = 0
                for t_ in te_:
                    o_ = (t_.get('obj') or t_) if isinstance(t_, dict) else {}
                    for k_ in ('m_elbowOffset', 'm_endOffset'):
                        xyz_ = (o_.get(k_) or {}).get('m_xyz')
                        if isinstance(xyz_, list) and any(isinstance(v_, float) and abs(v_) > 1e-9 for v_ in xyz_): ld_ = 1
                if not (inl_ and any(k_.split('|')[0] == 'Leader Line' for k_ in d)): _setp(d, 'Leader Line', 'Integer', ld_)          # stored parameter value wins (2024 Snowdon: 88 tags exact from the slot, offsets disagree); the offsets fill files without one (2025 Snowdon, 3880 values)
        if c == 'IndependentTag' and not os.environ.get('RVT_NOLEADER26') and not isinstance(((f.get('m_taggedEntitiesCell') or {}).get('m_taggedEntities')) if isinstance(f.get('m_taggedEntitiesCell'), dict) else None, list):          # 2026 layout: Leader Line = references[0].m_isLeaderEnabled (794 of 794 on Snowdon Structural; the offset heuristic gave 27 wrong)
            try:
                il_ = f['m_cellList']['obj']['m_cells'][0]['obj']['m_references'][0]['obj']['m_isLeaderEnabled']
                if il_ in (0, 1): _setp(d, 'Leader Line', 'Integer', il_)
            except Exception: pass
        if c == 'IndependentTag':                                        # Leader Type = m_taggedEntitiesCell.m_leaderEndCondition (1063 of 1063, 2024 Snowdon Electrical)
            tc2_ = f.get('m_taggedEntitiesCell') or {}; tc2_ = tc2_.get('obj') or tc2_
            if not tc2_:
                for c_ in (((f.get('m_cellList') or {}).get('obj') or {}).get('m_cells') or []):
                    co_ = (c_.get('obj') if isinstance(c_, dict) else None) or {}
                    if 'm_leaderEndCondition' in co_: tc2_ = co_; break
            if isinstance(tc2_.get('m_leaderEndCondition'), int): _setp(d, 'Leader Type', 'Integer', tc2_['m_leaderEndCondition'])
        for cl_ in (((f.get('m_cellList') or {}).get('obj') or {}).get('m_cells') or []):          # cell payloads keyed by field name, not by position
            co_ = (cl_.get('obj') if isinstance(cl_, dict) else None) or {}
            if c == 'FamilyInstance' and isinstance(co_.get('m_enableAnalyticalModel'), int): _setp(d, 'Enable Analytical Model', 'Integer', co_['m_enableAnalyticalModel'])    # 415 of 415 (2020 rst_basic)
            if c == 'ElementGroup' and isinstance(co_.get('m_groupId'), int) and co_['m_groupId'] < 1 << 62:                    # the group type id shows as Type / Type Id / Family / Family and Type (65 of 65, 2024 Facades)
                for nm_ in ('Type', 'Type Id', 'Family', 'Family and Type'): _setp(d, nm_, 'ElementId', co_['m_groupId'])
        if c == 'SpotElevation':                                         # Leader: a spot elevation with a zero leader-segment offset has no leader (315 of 315, 2024 Structural)
            segs_ = f.get('m_ArrSegInfo')
            if isinstance(segs_, list) and segs_:
                nz_ = 0
                for sg_ in segs_:
                    off_ = ((((sg_ or {}).get('m_oOffset2') or {}).get('obj') or {}).get('m_offset')) if isinstance(sg_, dict) else None
                    if isinstance(off_, list) and any(isinstance(v_, float) and abs(v_) > 1e-9 for v_ in off_): nz_ = 1
                _setp(d, 'Leader', 'Integer', nz_)
        if c == 'AngularDim' and not os.environ.get('RVT_NOANGLEAD') and not any(k_.split('|')[0] == 'Leader' for k_ in d): _setp(d, 'Leader', 'Integer', 1)          # Revit AngularDimension Leader = 1 in 132 of 132 (66 exports)
        if c == 'IndependentTag' and not os.environ.get('RVT_NOHOSTCOUNT') and not any(k_.split('|')[0] == 'Host Count' for k_ in d):          # Host Count is listed only for multi-host tags = number of tagged entities (Snowdon 2024 Structural: 31 of 31, single-host tags 763 of 763 unlisted)
            te_ = ((f.get('m_taggedEntitiesCell') or {}).get('m_taggedEntities')) if isinstance(f.get('m_taggedEntitiesCell'), dict) else None
            if isinstance(te_, list) and len(te_) > 1: _setp(d, 'Host Count', 'Integer', len(te_))
            elif not isinstance(te_, list) and not os.environ.get('RVT_NOHOSTCOUNT26'):          # 2026 layout: the references sit in m_cellList cells (m_references), 31 of 31 on Snowdon Structural 2026
                try:
                    for c_ in (f.get('m_cellList') or {}).get('obj', {}).get('m_cells') or []:
                        rf_ = (c_.get('obj') or {}).get('m_references')
                        if isinstance(rf_, list) and len(rf_) > 1: _setp(d, 'Host Count', 'Integer', len(rf_)); break
                except Exception: pass
        if c == 'SpanDirectionSymbol' and not os.environ.get('RVT_NOSPANLT') and not any(k_.split('|')[0] == 'Leader Type' for k_ in d): _setp(d, 'Leader Type', 'Integer', 0)          # 0 in all 41 span direction symbols of the 66 exports (2020-2026)
        if c == 'Floor' and _CUR_YR[0] >= 2024 and not os.environ.get('RVT_NOFLOORHA') and not any(k_.split('|')[0] == 'Has Association' for k_ in d): _setp(d, 'Has Association', 'Integer', 0)          # Revit lists 0 for 37 of 37 floors in the 2024-2026 exports (2023 has 5 ones of 85: not applied)
        if c == 'FamilySymbol' and not os.environ.get('RVT_NOCOUPLER'):          # rebar coupler symbols: Bar Size / End Treatment 1,2 are stored as element ids of built-in params -1154639/-1154640/-1154652/-1154653 (38 symbols, Snowdon 2024 Structural); Mass is then 0
            pl_ = ((f.get('m_pParams') or {}).get('obj') or {}).get('m_params') if isinstance(f.get('m_pParams'), dict) else None
            hit_ = False
            for q_ in (pl_ or []):
                try: pid_ = int(q_['m_paramId']) - (1 << 64); ei_ = int(q_['m_elemId'])
                except Exception: continue
                nm2_ = {-1154639: 'Bar Size 1', -1154640: 'Bar Size 2', -1154652: 'End Treatment 1', -1154653: 'End Treatment 2'}.get(pid_)
                if nm2_ and ei_ < 1 << 62:
                    hit_ = True
                    if not any(k_.split('|')[0] == nm2_ for k_ in d): _setp(d, nm2_, 'ElementId', ei_)
            if hit_ and not any(k_.split('|')[0] == 'Mass' for k_ in d): _setp(d, 'Mass', 'Double', 0.0)
        if c == 'RoomElem':                                              # Room Name / Room Number repeat the built-in Name / Number (stored by id -1006900 / -1006901 in the string parameter set; rme_basic 2020: 87 of 87 missing)
            for nm_, src_ in (('Room Name', 'Name'), ('Room Number', 'Number')):
                if not any(k_.split('|')[0] == nm_ for k_ in d) and isinstance(d.get(src_), str): _setp(d, nm_, 'String', d[src_])
        if c in ('RoomElem', 'SpaceElem'):                               # default people heat gains (internal units) of every room (1288 of 1288 in the corpus) and 98% of spaces
            for nm_, v_ in (('Latent Heat Gain per person', 630.91814901260966), ('Sensible Heat Gain per person', 788.6476862657621), ('Total Heat Gain per person', 1419.5658352783718)):
                if c == 'RoomElem' or not any(k_.split('|')[0] == nm_ for k_ in d): _setp(d, nm_, 'Double', v_)          # rooms always carry the default (the learned slot guess was wrong for 165 of 323 in rme_basic)
        if c in ('AnalyticalModelBeam', 'AnalyticalModelColumn', 'AnalyticalModelBrace') and not os.environ.get('RVT_NOMFORCE'):
            for nm_, id_ in (('Start Mx', -1060003), ('Start My', -1060004), ('Start Mz', -1060005), ('End Mx', -1060009), ('End My', -1060010), ('End Mz', -1060011)):
                if '%s|Double|%d' % (nm_, id_) not in d: d['%s|Double|%d' % (nm_, id_)] = 0.0      # member-force moments share their NAME with the Integer release flags (-1001520..-1001528): the flag value (1) was scored against the Double force; Revit reports 0 for all 370 beams of rst_basic 2022 (no analysis results stored)
        if c in ('RoomElem', 'SpaceElem') and isinstance(f.get('m_dRoomCavityRatio'), float):       # lighting analysis value stored on the record (rme_basic 2020: 81 of 81 exact)
            _setp(d, 'Room Cavity Ratio', 'Double', f['m_dRoomCavityRatio'])
        elif c == 'AnalyticalMember':                                    # end releases: m_cellList cells with m_releaseType (start, end); fixed (0) = no moment released, otherwise start Mx/My/Mz = 0/1/1, end 1/1/1 (2023 rst_advanced: 393 + 4 + 203 members, all exact)
            rt_ = [((c_.get('obj') if isinstance(c_, dict) else None) or {}).get('m_releaseType') for c_ in (((f.get('m_cellList') or {}).get('obj') or {}).get('m_cells') or [])]
            rt_ = [v_ for v_ in rt_ if isinstance(v_, int)]
            if len(rt_) >= 2:
                for nm_, v_, mm_ in (('Start', rt_[0], (0, 1, 1)), ('End', rt_[1], (1, 1, 1))):
                    _setp(d, nm_ + ' Release', 'Integer', v_)
                    for ax_, m_ in zip('xyz', mm_ if v_ else (0, 0, 0)): _setp(d, '%s M%s' % (nm_, ax_), 'Integer', m_)
        elif c == 'FamilyInstance':
            d.update(Gm.fam_instance(f, lv))
            re_ = d.pop('_refelev', None)
            if re_ is not None: refelev_[eid] = re_
            if sym is not None and isinstance(f.get('m_elevation'), float) and not any(k_.split('|')[0] == 'Head Height' for k_ in d):          # windows / doors: Head Height = sill (m_elevation) + type Height (-1001300)
                for p_ in (F.S_(sym, 'm_pParams', 'm_params') or []):
                    try: bid_ = _sid(p_['m_paramId'])
                    except Exception: continue
                    if bid_ == -1001300 and isinstance(p_.get('m_value'), float): _setp(d, 'Head Height', 'Double', f['m_elevation'] + p_['m_value']); break
            for c_ in (((f.get('m_cellList') or {}).get('obj') or {}).get('m_cells') or []):          # structural members: join cutbacks stored in the cell (m_cutbacks = [start, end]; rst_basic 2020: 139 / 117 members exact)
                co2_ = (c_.get('obj') if isinstance(c_, dict) else None) or {}
                for nm_, k_ in (('y Justification', 'm_yJustification'), ('z Justification', 'm_zJustification')):          # beam justification enums: first (start) entry (rst_advanced 2020: 397 of 397)
                    if isinstance(co2_.get(k_), list) and co2_[k_] and isinstance(co2_[k_][0], int): _setp(d, nm_, 'Integer', co2_[k_][0])
                if isinstance(co2_.get('m_yzJustification'), int): _setp(d, 'yz Justification', 'Integer', co2_['m_yzJustification'])
                for nm_, k_ in (('z Offset Value', 'm_zOffsets'), ('y Offset Value', 'm_yOffsets')):          # beam justification offsets: the START value is the parameter (Snowdon Structural 2024: -0.2083 of [-0.2083, 0.0])
                    if isinstance(co2_.get(k_), list) and co2_[k_] and isinstance(co2_[k_][0], float): _setp(d, nm_, 'Double', co2_[k_][0])
                cb_ = ((c_.get('obj') if isinstance(c_, dict) else None) or {}).get('m_cutbacks')
                if isinstance(cb_, list) and len(cb_) == 2 and all(isinstance(v_, float) for v_ in cb_):
                    _setp(d, 'Start Join Cutback', 'Double', cb_[0]); _setp(d, 'End Join Cutback', 'Double', cb_[1]); break
            if sym is not None and 'm_isHostPanelSym' in sym:          # curtain panel: its (derived) symbol stores the cell size; wall-type panels report Volume 0
                w = F.S_(sym, 'm_refs'); w = F.S_(w[0], 'm_width') if isinstance(w, list) and w else None
                h = F.S_(sym, 'm_refs'); h = F.S_(h[0], 'm_height') if isinstance(h, list) and h else None
                if isinstance(w, float) and isinstance(h, float):
                    d['Width'], d['Height'] = w, h
                    if w > 0 and h > 0: d['Area'] = w * h
                if sym.get('m_isHostPanelSym') == 1: d['Volume'] = 0.0
        elif c == 'SWall' or c.endswith('CenterLine') or c == 'CurveElem' or c.startswith('AnalyticalModel'):
            cu = Gm.primary_curve(f)
            if cu is not None and Gm.curve_length(cu) is not None: d['Length'] = Gm.curve_length(cu)
            ud = ((f.get('m_data') or {}).get('m_oUserData') or {}) if isinstance(f.get('m_data'), dict) else {}
            ud = ud.get('obj') if isinstance(ud, dict) and 'obj' in ud else ud
            if isinstance(ud, dict) and isinstance(ud.get('m_angle'), float): d['Slope'] = math.tan(ud['m_angle'])      # sketch line of a roof/floor/ceiling: Revit's Slope = rise/run = tan(m_angle)
        wr = f.get('m_witnessRefs')
        if isinstance(wr, list) and wr and 'Dim' in c: d['Count|Integer'] = len(wr)      # dimension strings: Revit's Count = number of references (witness lines)
        # universal lookups (class independent): category and design option come from the element header
        hf = x['eh'].get(eid) or {}
        if hf and not os.environ.get('RVT_KEEP_FALSE_EH'):      # c7x-opusyears 2026-11-23: a misaligned (false) ElementHeader read must not feed Category / Design Option (2023 rst_basic ParamElemExternal 1372251: 0 / 37027840 on the original, other garbage after an unrelated delete = a false read-back difference that refused a correct save)
            from rvt_entities import false_eh as _feh
            if _feh(hf): hf = {'m_designOptionId': -1}      # Main Model, as Revit 2022 reads the same element; no fallback to the record's own field (it read -4 here)
        UNIV = not os.environ.get('RVT_NOUNIV')
        def _sg(v):
            v = int(v); return v - (1 << 64) if v >= 1 << 63 else (v - (1 << 32) if 1 << 31 <= v < 1 << 32 else v)
        if UNIV: cid = hf.get('m_categroryId'); d['Category|ElementId'] = _sg(cid) if cid is not None else -1
        dop = hf.get('m_designOptionId', f.get('m_designOptionId')); dop = _sg(dop) if dop is not None else -1
        if UNIV: d['Design Option|ElementId'] = dop
        if UNIV: d['Design Option|String'] = 'Main Model' if dop == -1 else (recs.get(dop, {}).get('fields', {}).get('m_name') or 'Main Model')
        if eid in uid:
            d['UniqueId'] = uid[eid]; d['IfcGUID'] = st.get(eid) or ifcguid.from_unique(uid[eid])
            o = own.get(eid)
            if not st.get(eid) and c.endswith('CenterLine') and o is not None and o in uid: d['IfcGUID'] = st.get(o) or ifcguid.from_unique(uid[o])
        pre = dict(d)                                                    # values derived before the learned rules: a rule never replaces one of the same storage
        _ok = {'String': str, 'Integer': int, 'Double': float, 'ElementId': int}
        for bip, ru in ENUM.get(c, {}).items():
            nm = PNAMES.get(bip)
            ovr = nm == 'Category' and not os.environ.get('RVT_NOCATOVR')      # learned per-class Category beats the header category (centre lines, views, styles: header holds a sub-category)
            if nm is None: continue
            if (c, str(bip)) in _ENUM_DENY and not os.environ.get('RVT_ENUM_POSID'): continue     # learned constant ElementId of a user element of the training file: wrong in 2024 and 2026 Structural (38 values each), never right
            rs_ = ru['const'][0] if 'const' in ru else (ru.get('identity') or next(iter(ru['table'].values()))[0])
            if not ovr and ((nm + '|' + rs_) in pre or (nm in pre and isinstance(pre[nm], _ok.get(rs_, object)) and not (rs_ == 'Double' and isinstance(pre[nm], bool)))): continue
            if 'const' in ru: v = _cast(*ru['const']); stg_ = ru['const'][0]
            else:
                import learn_enum as _LE
                k = _LE._key(M.resolve(src, eid, ru['via'], ru['path']))
                hit = ru['table'].get(k) if k is not None else None
                if hit is None and ru.get('identity') and k is not None: hit = [ru['identity'], k.strip("'")]
                v = _cast(*hit) if hit else None; stg_ = hit[0] if hit else None
            if v is not None:
                d['%s|%s|%s' % (nm, stg_, bip)] = v                    # parameter-id key: same-name parameters keep separate values
                if nm not in d: d[nm] = v
                if ovr: d['Category|ElementId'] = v
        if c in _CATFIX and not os.environ.get('RVT_NOCATFIX'):          # classes whose header category is a sub-category / garbage: Revit export Category is constant (gt4new 2021 rst_basic + 2024 Structural: PropertySetElement -1 117/117, Viewer3d -2000279 25/25)
            for k_ in [k_ for k_ in d if k_ == 'Category' or k_.startswith('Category|ElementId')]: d[k_] = _CATFIX[c]
            d['Category|ElementId'] = _CATFIX[c]
        if c == 'Viewer' and not os.environ.get('RVT_NOCATFIX'):         # a Viewer's Category follows the class of the DBView it points to (rst_basic 2021 vs Revit export: 34/34)
            _vc = (recs.get(_sg(f.get('m_dbViewId'))) or {}).get('class') if f.get('m_dbViewId') is not None else None
            if _vc in _VIEWCAT:
                for k_ in [k_ for k_ in d if k_ == 'Category' or k_.startswith('Category|ElementId')]: d[k_] = _VIEWCAT[_vc]
                d['Category|ElementId'] = _VIEWCAT[_vc]
        if c == 'ConceptualConstructionType':                            # energy-analysis construction types: the type name is the symbol name
            sc_ = f.get('m_massSurfaceSubCategoryId')
            nm_ = _conceptual_name(path, f.get('m_conceptualConstructionTypeEnumAsInt'), _sid(sc_)) if sc_ is not None else None
            if isinstance(nm_, str) and nm_: _setp(d, 'Type Name', 'String', nm_)
        if c == 'FamilySymbol':                                          # a symbol's own family parameters (profile dims, door/window widths) by caption: exact, beat the positional learned guesses
            for k_, (v0_, vi_, vs_, ve_) in F.named_values({}, cap, f).items():
                if isinstance(v0_, float) and not vs_ and (ve_ is None or int(ve_) in (0xFFFFFFFF, 0xFFFFFFFFFFFFFFFF)): _setp(d, k_, 'Double', v0_)
        if c == 'FamilySymbol':                                          # built-in parameters stored in the symbol's own m_pParams (paramId = -bip): thermal / optical values, analytic construction
            for p_ in (F.S_(f, 'm_pParams', 'm_params') or []):
                try: bid_ = _sid(p_['m_paramId'])
                except Exception: continue
                nm_ = PNAMES.get(str(bid_)) if bid_ < -1000 else None
                if nm_ is None or not isinstance(p_.get('m_value'), float): continue
                if p_.get('m_str'): _setp(d, nm_, 'String', p_['m_str'])
                else: _setp(d, nm_, 'Double', p_['m_value'])
                if nm_ in d and not isinstance(d[nm_], str) and p_.get('m_str'): del d[nm_]
            if d.get('Category|ElementId') in (-2000023, -2000014):          # door / window types: Rough Width / Height absent = 0 (765 of 901 corpus values)
                for nm_ in ('Rough Width', 'Rough Height'):
                    if not any(k_.split('|')[0] == nm_ and '|Double' in k_ for k_ in d) and not isinstance(d.get(nm_), float): _setp(d, nm_, 'Double', 0.0)
        if c == 'FamilyInstance' and not any(k_.split('|')[0] == 'Elevation from Level' for k_ in d) and f.get('m_assocLevelId') in _INVALID:          # no level: Revit reports Elevation from Level 0 (rst_basic mass, rme_basic air terminals, commercial fixtures)
            _setp(d, 'Elevation from Level', 'Double', 0.0)
        if c == 'SWall' and f.get('m_assocLevelId') not in _INVALID and f.get('m_upToLevelId') not in _INVALID:          # level-constrained wall: Unconnected Height shows the real height (top level + top offset - base level - base offset), not the stored placeholder (4 m / 20 / 37.5 ft defaults)
            bl_, tl_ = lv.get(int(f['m_assocLevelId'])), lv.get(int(f['m_upToLevelId']))
            def _g(nm_):
                for k2_, v2_ in d.items():
                    if k2_.split('|')[0] == nm_ and isinstance(v2_, float): return v2_
                return 0.0
            if bl_ is not None and tl_ is not None: _setp(d, 'Unconnected Height', 'Double', (tl_ + _g('Top Offset')) - (bl_ + _g('Base Offset')))
        elif c == 'FamilyInstance' and any(k_.split('|')[0] == 'Enable Analytical Model' for k_ in d):
            ea_ = d.get('Enable Analytical Model|Integer')
            if ea_ is not None: _setp(d, 'Has Association', 'Integer', 1 if ea_ else 0)          # a physical member with its analytical model enabled has an association
        if c == 'SpotElevation' and not os.environ.get('RVT_NOSPOTZ') and isinstance(f.get('m_refPnts'), list) and f['m_refPnts'] and not any(k_.split('|')[0] == 'Single/Upper Value' for k_ in d):          # 2024 Snowdon Structural: reference-point z (152 of 315 exact, 121 are 2.5 in lower for an unknown reason), negative z shows 0 (30 of 30)
            z_ = f['m_refPnts'][0][2] if isinstance(f['m_refPnts'][0], list) and len(f['m_refPnts'][0]) > 2 else None
            if isinstance(z_, float): _setp(d, 'Single/Upper Value', 'Double', z_ if z_ >= 0 else 0.0)
        if c == 'CurveElem' and not os.environ.get('RVT_NOEXTWALL') and not any(k_.split('|')[0] == 'Extend into wall (to core)' for k_ in d):          # ModelLine: 0 -> 1, 1 -> 0 on m_data.m_oAssocProp.m_endFaceVersion (0 counterexamples in 11 files 2020-2024 + 2026, 1500+ values)
            try: efv_ = f['m_data']['m_oAssocProp']['obj']['m_endFaceVersion']
            except Exception: efv_ = None
            if efv_ in (0, 1): _setp(d, 'Extend into wall (to core)', 'Integer', 1 - efv_)
        tf_ = _TYPEID_FIELD.get(c)
        if tf_ and not os.environ.get('RVT_NOTYPEFIELD') and isinstance(f.get(tf_), int) and f[tf_] < 1 << 62 and not any(k_.split('|')[0] == 'Type Id' for k_ in d):          # classes whose parameter sets carry no Type Id: it is the record's own type field (WallSweep 51, ProfileRoof 49, SweepHost 37, StairsPath 22, StairsSupport 16, ArcWall 14, HVAC loads report 24 missing in c38)
            for nm_ in ('Type', 'Type Id', 'Family', 'Family and Type'): _setp(d, nm_, 'ElementId', f[tf_])
        if c in ('BasicWallType', 'FloorAttributes', 'RoofAttributes', 'CeilingAttributes') and isinstance(f.get('m_pCompoundStructure'), dict):          # compound-structure types: thickness = sum of the layer widths, Structural Material = the structure layer's material
            cs_ = f['m_pCompoundStructure']; cs_ = cs_.get('obj', cs_)
            ls_ = cs_.get('m_layers') or []
            ls_ = [l_ for l_ in ls_ if isinstance(l_, dict) and isinstance(l_.get('m_layerWidth'), float)]
            if ls_:
                tot_ = sum(l_['m_layerWidth'] for l_ in ls_)
                _setp(d, 'Width' if c == 'BasicWallType' else 'Default Thickness', 'Double', tot_)
                st_ = [l_.get('m_materialId') for l_ in ls_ if l_.get('m_layerFunction') == 1]
                sm_ = int(st_[0]) if st_ and st_[0] not in _INVALID else -1
                _setp(d, 'Structural Material', 'ElementId', sm_)
        if c == 'DBViewType' and isinstance(f.get('m_refLabelStr'), str): _setp(d, 'Default Reference Label', 'String', f['m_refLabelStr'])
        if c in ('Hub', 'ReferencePoint') and all(v_ is None for k_, v_ in d.items() if k_.split('|')[0] == 'Connection Status'):          # analytical hubs: Connection Status 2 when the connector has two references, else 0 (Residential 2020: 36 of 38)
            cm3_ = f.get('m_oConnectorManager') or f.get('m_pConnectorManager') or f.get('m_pConnectorMgr')
            if isinstance(cm3_, dict):
                cm3_ = cm3_.get('obj', cm3_); ar3_ = cm3_.get('m_connPtrArray') or []
                nr_ = max([len(((a_.get('obj') if isinstance(a_, dict) else None) or {}).get('m_arrRefs') or []) for a_ in ar3_] or [0])
                _setp(d, 'Connection Status', 'Integer', 2 if nr_ >= 2 else 0)
        if c == 'SWall':                                                  # curtain wall grid rules: ruleInst[0] / [1] = the two grid directions (Arch_Link 2021: Number -1013306 / -1013307 = m_fixedNum, Justification -1013304 / -1013305 = m_justify)
            hm_ = f.get('m_hostObjMiscData'); hm_ = hm_.get('obj', hm_) if isinstance(hm_, dict) else {}
            dr_ = (hm_.get('m_oCGDrivers') or [None])[0] if isinstance(hm_, dict) else None
            dr_ = dr_.get('obj', dr_) if isinstance(dr_, dict) else {}
            ri_ = dr_.get('m_ruleInst') if isinstance(dr_, dict) else None
            if isinstance(ri_, list) and len(ri_) >= 2:
                for i_, (np_, jp_) in enumerate(((-1013306, -1013304), (-1013307, -1013305))):
                    if isinstance(ri_[i_], dict):
                        if isinstance(ri_[i_].get('m_fixedNum'), int): d['Number|Integer|%d' % np_] = ri_[i_]['m_fixedNum']
                        if isinstance(ri_[i_].get('m_justify'), int): d['Justification|Integer|%d' % jp_] = ri_[i_]['m_justify']
        if c == 'FamilyInstance':                                        # fitting connectors: Maximum / Minimum Size = largest / smallest connector width or diameter (Snowdon Plumbing 2024)
            ws_ = []
            for cl_ in (((f.get('m_cellList') or {}).get('obj') or {}).get('m_cells') or []):
                fd_ = ((cl_.get('obj') if isinstance(cl_, dict) else None) or {}).get('m_oFittingData')
                fd_ = fd_.get('obj', fd_) if isinstance(fd_, dict) else None
                for cd_ in (fd_ or {}).get('m_connectorData') or []:
                    w_ = ((cd_.get('obj') if isinstance(cd_, dict) else None) or {}).get('m_widthOrDiameter')
                    if isinstance(w_, float) and w_ > 0: ws_.append(w_)
            if ws_ and not any(k_.split('|')[0] in ('Maximum Size', 'Minimum Size') and isinstance(v_, float) for k_, v_ in d.items()): _setp(d, 'Maximum Size', 'Double', max(ws_)); _setp(d, 'Minimum Size', 'Double', min(ws_))
        if c == 'AnalyticalModelColumn':                                 # 2020-2022 analytical columns: Base = m_startReleases, Top = m_endReleases (Commercial 2020 182945: Base Release 1, Mx 0 My 1 Mz 1 / Top Release 1, Mx My Mz 1)
            for pf_, rk_ in (('Base', 'm_startReleases'), ('Top', 'm_endReleases')):
                rl_ = f.get(rk_)
                if isinstance(rl_, dict):
                    if isinstance(rl_.get('m_releaseType'), int): _setp(d, pf_ + ' Release', 'Integer', rl_['m_releaseType'])
                    for ax_ in ('Fx', 'Fy', 'Fz', 'Mx', 'My', 'Mz'):
                        if isinstance(rl_.get('m_' + ax_), int): _setp(d, '%s %s' % (pf_, ax_), 'Integer', rl_['m_' + ax_])
        if c in ('RbsDuctCurve', 'RbsFlexDuctCurve') and _yr_ >= 2024:          # Relative Roughness = duct roughness 0.0003 ft / hydraulic diameter (Snowdon HVAC / Plumbing 2024: 1076 + 181 of 1257)
            hd_ = d.get('Hydraulic Diameter')
            if isinstance(hd_, float) and hd_ > 0: _setp(d, 'Relative Roughness', 'Double', 0.0003 / hd_)
        cm_ = f.get('m_pConnectorManager') or f.get('m_pConnectorMgr')          # MEP section number: the connectors' modifier m_nSection (rme_basic 2020 ducts 425 of 449)
        if isinstance(cm_, dict) and not any(k_.split('|')[0] == 'Section' for k_ in d):
            cm_ = cm_.get('obj') or cm_; secs_ = []
            for cp_ in cm_.get('m_connPtrArray') or []:
                for md_ in ((cp_.get('obj') if isinstance(cp_, dict) else None) or {}).get('m_modifiers') or []:
                    ns_ = ((md_.get('obj') if isinstance(md_, dict) else None) or {}).get('m_nSection')
                    if isinstance(ns_, int) and 0 <= ns_ < 100000: secs_.append(ns_)
            if secs_: _setp(d, 'Section', 'Integer', secs_[0])
            if secs_ and secs_[0] == 0 and c in ('RbsDuctCurve', 'RbsPipeCurve', 'RbsFlexDuctCurve', 'RbsFlexPipeCurve', 'RbsConduitCurve'): _setp(d, 'System Type', 'ElementId', -1)          # section 0 = not part of any system (rme_basic 408694: stale stored system type, Revit -1)
            if secs_ and secs_[0] == 0 and c in ('RbsDuctCurve', 'RbsPipeCurve', 'RbsFlexDuctCurve', 'RbsFlexPipeCurve') and not os.environ.get('RVT_NOUNDEFCLASS'): _setp(d, 'System Classification', 'String', 'Undefined')          # a run outside any system (rme_basic 2020: 292 ducts)
        if c == 'FamilyInstance' and d.get('Category|ElementId') == -2001320 and (not any(k_.split('|')[0] == 'Length' for k_ in d) or not os.environ.get('RVT_NOZEROLEN')):          # (a stored 0.0 is replaced too: 606873 Snowdon 2024) structural framing Length = the location curve length (rst_basic 2020: 21 missing; Revit 13.9193 vs curve 13.91942)
            cu_ = Gm.primary_curve(f)
            if cu_ is not None and Gm.curve_length(cu_) is not None:
                if isinstance(d.get('Length'), float): del d['Length']          # a stored 0.0 or a type-level value (rst_advanced 2020 124559: 2.6247 vs Revit 24.0) is replaced by the member line
                _setp(d, 'Length', 'Double', Gm.curve_length(cu_))
        if _yr_ >= 2026:                                                  # OmniClass -> Classification (2026); electrical circuits: Core Type 0, Circuit State 0
            for k_ in [k_ for k_ in d if k_.split('|')[0] in ('OmniClass Number', 'OmniClass Title')]:
                k2_ = k_.replace('OmniClass', 'Classification')
                if k2_ not in d: d[k2_] = d[k_]
            if c == 'RbsElectricalSystem': _setp(d, 'Core Type', 'Integer', 0); _setp(d, 'Circuit State', 'Integer', 0)
        ac_ = next((v_ for k_, v_ in d.items() if k_.split('|')[0] == 'Assembly Code' and isinstance(v_, str)), None)          # Assembly Description = the description of the Uniformat assembly code (46 codes in the corpus, unambiguous)
        if ac_ and ac_ in _ASSEMBLY_DESC and not any(k_.split('|')[0] == 'Assembly Description' for k_ in d): _setp(d, 'Assembly Description', 'String', _ASSEMBLY_DESC[ac_])
        for (c2_, nm2_, stg2_), v2_ in _DEFAULT_PARAMS.items():          # default when the record gave nothing (Revit reports the value 0 for these)
            if c == c2_ and not any(k_.split('|')[0] == nm2_ for k_ in d): _setp(d, nm2_, stg2_, v2_)
        for (c2_, nm2_, stg2_), v2_ in _CONST_PARAMS.items():          # parameters Revit reports as a constant for the class (>= 97 % of the corpus values; each rule probe-checked)
            if c == c2_ and (nm2_ not in _CONST_FORCE or True): _setp(d, nm2_, stg2_, v2_)
        if _yr_ >= 2026 and d.get('Category|ElementId') == -2001320:          # Revit 2026: a structural framing member's 'Length' is 'System Length' (Snowdon Structural 2026: 942 members, no 'Length')
            lv_ = next((v_ for k_, v_ in d.items() if k_.split('|')[0] == 'Length' and isinstance(v_, float)), None)
            if lv_ is not None: _setp(d, 'System Length', 'Double', lv_)
        if _yr_ >= 2025:                                                  # Revit 2025 renamed the electrical loads: 'Apparent Load' / 'True Load' -> 'Apparent Power' / 'True Power' (also the Branch Circuit / Feed Through Lugs variants)
            for k_ in [k_ for k_ in d if 'Apparent Load' in k_ or 'True Load' in k_]:
                k2_ = k_.replace('Apparent Load', 'Apparent Power').replace('True Load', 'True Power')
                if k2_ not in d: d[k2_] = d[k_]
        for k_ in [k_ for k_, v_ in d.items() if isinstance(v_, int) and not isinstance(v_, bool) and v_ == 0xFFFFFFFF]: d[k_] = -1          # an int parameter never holds uint32 max: it is the -1 'none' sentinel (RoomElem Occupancy Unit, 1812 values)
        out[eid] = {'class': c, 'params': d}
    if geom:
        import rvt_elemmesh as EM, rvt_geomparams as GP
        doc = EM.Doc(path)
        _rv_flag_ = next((r_['fields'].get('m_computeRoomVolumes') for r_ in recs.values() if r_['class'] == 'AreaSettingsElem'), 1)
        try: _rv_year_ = int(_file_year(path))
        except Exception: _rv_year_ = 0
        for eid, o in out.items():
            if o['class'] == 'RoomElem' and eid in doc.res:
                try:
                    for k_, v_ in GP.room_params(doc, eid).items(): o['params'][k_] = v_
                    if not os.environ.get('RVT_NOROOMVOL'):          # Volume: only with the project's 'Compute room volumes' setting (AreaSettingsElem.m_computeRoomVolumes; Arch_Link 98 of 98 rooms 0); MEP spaces of 2024+ Snowdon files are 0 (7 of 7 files)
                        isroom_ = o['params'].get('Category|ElementId') == -2000160
                        if (isroom_ and _rv_flag_ == 0) or (not isroom_ and _rv_year_ >= 2024): o['params'].pop('Volume', None); _setp(o['params'], 'Volume', 'Double', 0.0)
                        if not isroom_ and _rv_year_ >= 2024:          # Snowdon (2024+) MEP spaces are not enclosed: Area, Perimeter and Volume 0 in 7 of 7 files (gt4 HVAC 2024: 67 of 67)
                            for k_ in ('Area', 'Perimeter'):
                                for kk_ in [kk_ for kk_ in o['params'] if kk_.split('|')[0] == k_]: o['params'].pop(kk_)
                                _setp(o['params'], k_, 'Double', 0.0)
                except Exception: pass
                continue
            if o['class'] not in ('FamilyInstance', 'SWall') and o['class'] not in GP.HOSTS or eid not in doc.res: continue
            cat = o['params'].get('Category|ElementId', -1)
            try: gp = GP.geom_params(doc, eid, recs[eid]['fields'], cat, o['class'])
            except Exception: continue
            if cat == -2000170 and not os.environ.get('RVT_NOPANEL0') and not any(k_ in gp for k_ in ('Volume', 'Area')):          # curtain panel without a solid (degenerate 0 x 0 glazing cell): Revit reports Volume / Area 0 (rme_basic 2020: 352 of 352 Verglasung panels without geometry)
                for k_ in ('Volume', 'Area'):
                    if not any(kk_.split('|')[0] == k_ for kk_ in o['params']): _setp(o['params'], k_, 'Double', 0.0)
            exact = set()
            if 'Width' in o['params'] and 'Height' in o['params'] and (cat == -2000170 or os.environ.get('RVT_OLDAREAEXACT')): exact |= {'Width', 'Height', 'Area'}      # curtain panel cell from its symbol (exact)
            if o['params'].get('Volume') == 0.0: exact.add('Volume')                                      # wall-type curtain panel
            for k, v in gp.items():
                if k in ('Width', 'Height') and cat == -2000023 and o['params'].get(k) not in (None, 0, 0.0): continue       # door sizes from the mesh only when the type gives none
                if k in ('Elevation at Top', 'Elevation at Bottom') and any(kk.split('|')[0] == k for kk in o['params']): continue          # only fill where the stored value is absent
                if k not in exact: o['params'][k] = v
    # rooms / spaces: Area per Person = the space type's m_dAreaPerPerson (HVACLoadSpaceTypeElem named by m_gbxmlSpaceTypeId), rooms without a type 28.57 m2 (307.54 ft2: 78 of 78 rooms, rme_basic 2020); Number of People = Area / Area per Person (gt: 197.0425 / 215.2782 = 0.91529)
    for eid, o in list(out.items()):
        if o['class'] not in ('RoomElem', 'SpaceElem') or eid not in recs: continue
        tid_ = recs[eid]['fields'].get('m_gbxmlSpaceTypeId'); tid_ = int(tid_) if isinstance(tid_, int) else None
        app_ = None
        if tid_ is not None and tid_ in recs and recs[tid_]['class'] == 'HVACLoadSpaceTypeElem' and isinstance(recs[tid_]['fields'].get('m_dAreaPerPerson'), float): app_ = recs[tid_]['fields']['m_dAreaPerPerson']
        elif o['params'].get('Category|ElementId') == -2000160: app_ = 307.54029762027778
        if app_ and app_ > 0:
            _setp(o['params'], 'Area per Person', 'Double', app_)
            ar_ = o['params'].get('Area|Double', o['params'].get('Area'))
            if o['params'].get('Category|ElementId') == -2000160 and not os.environ.get('RVT_OLDROOMPEOPLE'): _setp(o['params'], 'Number of People', 'Double', 0.0)          # rooms never carry people (gt4 2020-2023: 925 of 925 rooms 0; spaces compute Area / Area per Person)
            elif isinstance(ar_, float): _setp(o['params'], 'Number of People', 'Double', ar_ / app_)
    # MEP fittings / accessories: Revit's Area is 0 except for transitions / reducers / conduit bodies (gt4: Pipe 'Elbow/Tee/Bend/Cap/Plug', Duct 'Takeoff/Elbow/Tee/Endcap/Cross/Union', Conduit and Cable tray elbows, valves: 0 of ~25000; Transition / Reducer: all nonzero)
    for eid, o in list(out.items()):
        if o['class'] != 'FamilyInstance' or o['params'].get('Category|ElementId') not in (-2008049, -2008010, -2008128, -2008126, -2008055): continue
        t_ = o['params'].get('Type Id'); fn_ = (out.get(t_) or {}).get('params', {}).get('Family Name') if isinstance(t_, int) else None
        if isinstance(fn_, str) and not any(w_ in fn_ for w_ in ('Transition', 'Reducer', 'Body')): _setp(o['params'], 'Area', 'Double', 0.0)
    # analytical members take the physical member's Length (FamilyInstance.m_oFamInstUserData.m_analyticalModelId)
    for eid, o in list(out.items()):
        if o['class'] == 'FamilyInstance' and 'Length' in o['params']:
            am = F.S_(recs[eid]['fields'], 'm_oFamInstUserData', 'm_analyticalModelId')
            if am is not None and int(am) in out and out[int(am)]['class'].startswith('AnalyticalModel'): out[int(am)]['params'].setdefault('Length', o['params']['Length'])
    # structural framing: Elevation at Top / Bottom of horizontal members from the reference level + offset, the z justification and the section depth (type Height / Diameter); 0 for sloped members and 'origin' justification (rst_basic 2020 gt: 256+18 members)
    for e_, re_ in refelev_.items():                                 # the member's own m_refLevelElev beats the learned host-sketch-plane rule that listed first (it gave the host level's z: 30 wrong per rst_basic file; own-field rule 0 bad of 664); a value within 1e-9 is kept (last-bit differences scored wrong)
        o_ = out.get(e_)
        if o_ is not None and re_ == 0.0 and not os.environ.get('RVT_NOREFELEVPREF'):          # only the exact 0.0 field value: for non-zero values the learned rule is right on Snowdon 2024 (6 elements where the own field is 0.5 ft off)
            cur_ = next((v_ for k_, v_ in o_['params'].items() if k_.split('|')[0] == 'Reference Level Elevation' and isinstance(v_, float)), None)
            if cur_ is None or abs(cur_ - re_) >= 1e-9: _setp(o_['params'], 'Reference Level Elevation', 'Double', re_)
        o_ = out.get(e_)
        if o_ is None or o_['params'].get('Category|ElementId') != -2001320: continue
        p_ = o_['params']; so_, eo_ = p_.get('Start Level Offset'), p_.get('End Level Offset')
        if not isinstance(so_, float) or not isinstance(eo_, float): continue
        zj_ = p_.get('z Justification|Integer', p_.get('z Justification')); top_ = bot_ = 0.0
        sid_ = F.S_(recs[e_]['fields'], 'm_pInstanceInfo', 'm_symbolId'); sym_ = recs.get(int(sid_), {}).get('fields') if sid_ is not None else None
        dep_ = None
        if sym_ is not None:
            nv_ = F.named_values({}, cap, sym_)
            for k_ in ('Height', 'Diameter', 'Depth', 'h', 'd'):
                if k_ in nv_ and isinstance(nv_[k_][0], float) and nv_[k_][0] > 0: dep_ = nv_[k_][0]; break
        if dep_ is None and sid_ is not None and not os.environ.get('RVT_NOSYMDEPTH'):          # symbols without named values (2026 Snowdon steel sections: 479 of 479 members): the depth is the symbol's own Height parameter
            sp_ = (out.get(int(sid_)) or {}).get('params', {})
            for k_ in ('Height|Double', 'Depth|Double', 'd|Double', 'Diameter|Double'):
                if isinstance(sp_.get(k_), float) and sp_[k_] > 0: dep_ = sp_[k_]; break
        if abs(so_ - eo_) < 1e-6 and dep_ is not None and zj_ in (0, 1, 2):
            zo_ = p_.get('z Offset Value|Double', p_.get('z Offset Value')); z_ = re_ + so_ + (zo_ if isinstance(zo_, float) else 0.0)          # the instance's z offset (e.g. 0.1837 on the 50x200 timbers) shifts the member line
            top_, bot_ = {0: (z_, z_ - dep_), 1: (z_ + dep_ / 2, z_ - dep_ / 2), 2: (z_ + dep_, z_)}[zj_]
        elif abs(so_ - eo_) < 1e-6 and zj_ in (0, 1, 2): continue
        elif abs(so_ - eo_) < 1e-6 and zj_ == 3 and sym_ is not None and _CUR_YR[0] >= 2022 and not os.environ.get('RVT_NOROTBOX'):          # origin justification, rectangular B x D section rotated by Cross-Section Rotation: the section's reference is its (-B/2, +D/2) point, so centre z = line z + D/2 cos + B/2 sin, vertical half extent = (|B sin| + |D cos|) / 2 (rst_basic 2022/2023: 96 beams exact; Revit 2020/2021 report 0 for them, so only year >= 2022)
            nv_ = F.named_values({}, cap, sym_); B_, D_ = (nv_.get('B') or (None,))[0], (nv_.get('D') or (None,))[0]; th_ = p_.get('Cross-Section Rotation')
            if isinstance(B_, float) and isinstance(D_, float) and isinstance(th_, float) and B_ > 0 and D_ > 0:
                zo_ = p_.get('z Offset Value|Double', p_.get('z Offset Value')); z_ = re_ + so_ + (zo_ if isinstance(zo_, float) else 0.0)
                c_ = z_ + D_ / 2 * math.cos(th_) + B_ / 2 * math.sin(th_); h_ = (abs(B_ * math.sin(th_)) + abs(D_ * math.cos(th_))) / 2
                top_, bot_ = c_ + h_, c_ - h_
        _setp(p_, 'Elevation at Top', 'Double', top_); _setp(p_, 'Elevation at Bottom', 'Double', bot_)
    # reference points: Location Mark = the two nearest non-parallel straight grids with the signed plan offset in mm (positive towards +x / +y), letters before digits, '(0)' omitted (2023 rst_advanced: 467 of 499 exact; curved grids not handled)
    gr_ = []
    for e_, r_ in recs.items():
        if r_['class'] != 'Grid' or e_ not in out: continue
        sf_ = (F.S_(r_['fields'], 'm_pSurface') or {}); sf_ = sf_.get('obj', sf_) if isinstance(sf_, dict) else {}
        nm_ = out[e_]['params'].get('Name')
        if not isinstance(sf_, dict) or 'm_origin' not in sf_ or not isinstance(nm_, str): continue
        for k_ in ('m_xVec', 'm_yVec'):
            v_ = sf_.get(k_)
            if isinstance(v_, list) and len(v_) == 3 and abs(v_[2]) < 1e-6 and math.hypot(v_[0], v_[1]) > 0.5:
                h_ = math.hypot(v_[0], v_[1]); gr_.append((nm_, sf_['m_origin'][0], sf_['m_origin'][1], v_[0] / h_, v_[1] / h_)); break
    if len(gr_) >= 2:
        def _lm_n(g_):
            nx_, ny_ = -g_[4], g_[3]
            return (nx_, ny_) if (nx_ + ny_) > 1e-9 or (abs(nx_ + ny_) <= 1e-9 and nx_ - ny_ > 0) else (-nx_, -ny_)
        def _lm(t_):
            cand_ = sorted(((abs((t_[0] - g_[1]) * _lm_n(g_)[0] + (t_[1] - g_[2]) * _lm_n(g_)[1]), g_) for g_ in gr_), key=lambda z_: z_[0])
            pick_ = []
            for dist_, g_ in cand_:
                if all(abs(g_[3] * q_[3] + g_[4] * q_[4]) < 0.5 for _d, q_ in pick_): pick_.append((dist_, g_))
                if len(pick_) == 2: break
            if len(pick_) < 2: return None
            parts_ = []
            for _d, g_ in pick_:
                ft_ = (t_[0] - g_[1]) * _lm_n(g_)[0] + (t_[1] - g_[2]) * _lm_n(g_)[1]; mm_ = round(ft_ * 304.8)
                parts_.append(g_[0] if mm_ == 0 else '%s(%s)' % (g_[0], _ftin(ft_) if _yr_ >= 2024 and not os.environ.get('RVT_LMMM') else mm_))
            return '-'.join(sorted(parts_, key=lambda q_: (q_[0].isdigit(), q_)))
        for e_, o_ in out.items():
            if o_['class'] == 'ReferencePoint': t_ = F.S_(recs[e_]['fields'], 'm_Trf', 'm_or'); nm_ = 'Location Mark'
            elif o_['class'] == 'FamilyInstance' and o_['params'].get('Category|ElementId') == -2001330: t_ = F.S_(recs[e_]['fields'], 'm_pInstanceInfo', 'm_Trf', 'm_or'); nm_ = 'Column Location Mark'      # structural columns: same mark at the column's base point
            else: continue
            if not isinstance(t_, list) or len(t_) < 2: continue
            v_ = _lm(t_)
            if v_: _setp(o_['params'], nm_, 'String', v_)
    if not os.environ.get('RVT_NOHOST'): _host_params(out, recs)
    if not os.environ.get('RVT_NORBN'): _rebar_number(out, recs)
    if not os.environ.get('RVT_NOVIEWSHEET'): _view_sheet_params(out, recs)
    if not os.environ.get('RVT_NOVIEWREF'): _view_referencing_params(out, recs)
    if not os.environ.get('RVT_NODEP'): _view_dependency(out, recs)
    if not os.environ.get('RVT_NOCOVER'): _rebar_cover_params(out, recs)
    if not os.environ.get('RVT_NOVPCOPY'): _viewport_view_params(out, recs)
    for eid_, o_ in out.items():          # LinearDimString Total Length = sum of the segment values (Snowdon 2024: 81 of 90 multi-segment strings are the sum; the learned map gave the first segment)
        if o_['class'] != 'LinearDimString' or os.environ.get('RVT_NODIMSUM'): continue
        try:
            eqi_ = recs[eid_]['fields'].get('m_ArrEqualityFormulaInfo_DimEqSegInfoArr') or {}; eq_ = (eqi_.get('m_arr') or []) if eqi_.get('m_isLazy') == 1 else []
            if eq_ and not os.environ.get('RVT_NODIMEQ') and ((eq_[0].get('m_values') or [{}])[0].get('m_value') == -1.0):          # equality (EQ) dimension: Revit reports -(number of segments) as Total Length and -1 as Value (Snowdon 2024: 7 of 7)
                ns_ = len(recs[eid_]['fields']['m_ArrSegInfo'])
                _setp(o_['params'], 'Total Length', 'Double', float(-ns_))
                if ns_ == 1: _setp(o_['params'], 'Value', 'Double', -1.0)
                continue
        except Exception: pass
        try:
            sg_ = [x_.get('m_lockedValue') for x_ in recs[eid_]['fields']['m_ArrSegInfo']]
            if len(sg_) > 1 and all(isinstance(x_, float) for x_ in sg_): _setp(o_['params'], 'Total Length', 'Double', sum(sg_))
        except Exception: pass
    for o_ in out.values():          # Area elements (category Areas -2003200): Area Type is the String 'Gross Building Area' in 180 of 180 Revit rows (2020-2026), the reader had the raw ElementId
        if o_['class'] == 'RoomElem' and not os.environ.get('RVT_NOAREATYPE') and o_['params'].get('Category|ElementId') == -2003200:
            for k_ in [k_ for k_ in o_['params'] if k_.startswith('Area Type|')]: del o_['params'][k_]
            o_['params']['Area Type|String'] = 'Gross Building Area'
    ha_ = any(o_['params'].get('Has Association|Integer', o_['params'].get('Has Association', 0)) == 1 for o_ in out.values() if o_['class'] == 'FamilyInstance')          # 2023+: analytical members are associated when the file's physical members are (rst_advanced 2023: all 1, rst_basic 2023: all 0)
    for o_ in out.values():
        if o_['class'] in ('AnalyticalMember', 'AnalyticalPanel'): _setp(o_['params'], 'Has Association', 'Integer', 1 if ha_ else 0)
    for eid_, o_ in out.items():                                      # AnalyticalMember Physical Material Asset = name of the structural asset (PropertySetElement) of its material
        if o_['class'] not in ('AnalyticalMember', 'AnalyticalPanel'): continue
        try:
            mid_ = recs[eid_]['fields'].get('m_materialId'); mt_ = recs[int(mid_)]['fields'].get('m_pMaterial'); mt_ = mt_.get('obj', mt_)
            for s_ in ((mt_ or {}).get('m_assetMap') or {}).get('m_sharedAssetIdMap') or []:
                if (((s_.get('first') or {}).get('m_value') or {}).get('m_guid')) == '2df6c9ede4489e4aabb922c8664c012c':
                    pp2_ = out.get(_sid(s_.get('second')), {}).get('params', {}); nm_ = pp2_.get('Property Set Name|String', pp2_.get('Property Set Name', pp2_.get('Name')))
                    if isinstance(nm_, str): _setp(o_['params'], 'Physical Material Asset', 'String', nm_)
                    break
        except Exception: pass
    if not os.environ.get('RVT_NOFABRIC'):          # FabricSheetType (2026 Snowdon Structural, 23 of 23 types): Width = (major wires - 1) x major spacing, Length = (minor wires - 1) x minor spacing, Overall Length/Width add the overhangs, reinforcement area = pi d^2/4 / spacing (d = wire type Nominal Diameter), Sheet Mass per Unit Area = Sheet Mass / (Overall Width x Overall Length), Physical Material Asset from the material
        for eid_, o_ in out.items():
            if o_['class'] != 'FabricSheetType' or eid_ not in recs: continue
            pp_ = o_['params']; f_ = recs[eid_]['fields']
            def _has(n_): return any(k_.split('|')[0] == n_ for k_ in pp_)
            try:
                for n_, k_ in (('Minor Start Overhang', 'm_minorStartOverhang'), ('Minor End Overhang', 'm_minorEndOverhang'), ('Major Start Overhang', 'm_majorStartOverhang'), ('Major End Overhang', 'm_majorEndOverhang')):
                    if not _has(n_) and isinstance(f_.get(k_), float): _setp(pp_, n_, 'Double', f_[k_])
                MN_, mN_, MS_, mS_ = f_.get('m_majorNumberOfWires'), f_.get('m_minorNumberOfWires'), f_.get('m_majorSpacing'), f_.get('m_minorSpacing')
                g_ = lambda n_: next((v_ for k_, v_ in pp_.items() if k_.split('|')[0] == n_ and isinstance(v_, float)), None)
                if isinstance(MN_, int) and isinstance(MS_, float) and MN_ > 0 and not _has('Width'): _setp(pp_, 'Width', 'Double', (MN_ - 1) * MS_)
                if isinstance(mN_, int) and isinstance(mS_, float) and mN_ > 0 and not _has('Length'): _setp(pp_, 'Length', 'Double', (mN_ - 1) * mS_)
                w_, l_ = g_('Width'), g_('Length')
                if w_ is not None and not _has('Overall Width') and g_('Minor Start Overhang') is not None and g_('Minor End Overhang') is not None: _setp(pp_, 'Overall Width', 'Double', w_ + g_('Minor Start Overhang') + g_('Minor End Overhang'))
                if l_ is not None and not _has('Overall Length') and g_('Major Start Overhang') is not None and g_('Major End Overhang') is not None: _setp(pp_, 'Overall Length', 'Double', l_ + g_('Major Start Overhang') + g_('Major End Overhang'))
                ow_, ol_, sm_ = g_('Overall Width'), g_('Overall Length'), g_('Sheet Mass')
                if ow_ and ol_ and sm_ is not None and not _has('Sheet Mass per Unit Area'): _setp(pp_, 'Sheet Mass per Unit Area', 'Double', sm_ / (ow_ * ol_))
                for pre_, wk_, sp_ in (('Major', 'Major Direction Wire Type', mS_ if False else MS_), ('Minor', 'Minor Direction Wire Type', mS_)):
                    wid_ = pp_.get(wk_); d_ = (out.get(wid_) or {}).get('params', {}).get('Nominal Diameter') if isinstance(wid_, int) else None
                    if isinstance(d_, float) and isinstance(sp_, float) and sp_ > 0 and not _has(pre_ + ' Reinforcement Area'): _setp(pp_, pre_ + ' Reinforcement Area', 'Double', math.pi * d_ * d_ / 4 / sp_)
                mat_ = pp_.get('Material')
                if isinstance(mat_, int) and not _has('Physical Material Asset'):
                    mt_ = recs[mat_]['fields'].get('m_pMaterial'); mt_ = mt_.get('obj', mt_)
                    for s_ in ((mt_ or {}).get('m_assetMap') or {}).get('m_sharedAssetIdMap') or []:
                        if (((s_.get('first') or {}).get('m_value') or {}).get('m_guid')) == '2df6c9ede4489e4aabb922c8664c012c':
                            pp2_ = out.get(_sid(s_.get('second')), {}).get('params', {}); nm_ = pp2_.get('Property Set Name|String', pp2_.get('Property Set Name', pp2_.get('Name')))
                            if isinstance(nm_, str): _setp(pp_, 'Physical Material Asset', 'String', nm_)
                            break
            except Exception: pass
    for eid_, o_ in out.items():                                      # System Classification of a run = the classification of its system type (m_basicSystemType enum, 15 values measured on 4 MEP files)
        if o_['class'] not in ('RbsDuctCurve', 'RbsPipeCurve', 'RbsFlexDuctCurve', 'RbsFlexPipeCurve'): continue
        st_ = o_['params'].get('System Type|ElementId', o_['params'].get('System Type'))
        if isinstance(st_, int) and st_ in recs:
            cl_ = _SYSCLASS.get(recs[st_]['fields'].get('m_basicSystemType')) if recs[st_]['class'] in ('RbsHvacSystemType', 'RbsPipingSystemType') else None
            if cl_ and not any(k_.split('|')[0] == 'System Classification' and isinstance(v_, str) for k_, v_ in o_['params'].items()): _setp(o_['params'], 'System Classification', 'String', cl_)
    _ct_ = _const_table().get(str(_yr_), {}) if not os.environ.get('RVT_NOCONST') else {}          # parameters every element of a class lists with one value in that year's Revit exports (build_const_params.py)
    for o_ in out.values():
        for nm_, stg_, v_ in _ct_.get(o_['class'], ()):
            if not any(k_.split('|')[0] == nm_ for k_ in o_['params']): _setp(o_['params'], nm_, stg_, v_)
    if not os.environ.get('RVT_NORSCONST'):                           # RebarShape constants: in all 66 Revit exports (466 shapes) Family Name 'Rebar Shape', Shape/Type Image -1, End Treatments -1 (398), no counterexample
        for o_ in out.values():
            if o_['class'] != 'RebarShape': continue
            pp_ = o_['params']
            for nm_, stg_, v_ in (('Family Name', 'String', 'Rebar Shape'), ('Shape Image', 'ElementId', -1), ('Type Image', 'ElementId', -1), ('End Treatment At Start', 'ElementId', -1), ('End Treatment At End', 'ElementId', -1)):
                if not any(k_.split('|')[0] == nm_ for k_ in pp_): _setp(pp_, nm_, stg_, v_)
    if _yr_ >= 2025:                                                  # Revit 2025+ view / viewport parameters that are constant -1 (Sheet Collection, Referencing Sheet Collection) and, from 2026, Saved Position -1 / View Anchor 0
        for o_ in out.values():
            pp_ = o_['params']
            if any(k_.split('|')[0] == 'Sheet Number' for k_ in pp_):
                _setp(pp_, 'Sheet Collection', 'ElementId', -1)
                if any(k_.split('|')[0] == 'Referencing Sheet' for k_ in pp_): _setp(pp_, 'Referencing Sheet Collection', 'ElementId', -1)
                if _yr_ >= 2026: _setp(pp_, 'Saved Position', 'ElementId', -1); _setp(pp_, 'View Anchor', 'Integer', 0)
    _vf_first = {}
    for k_, r_ in recs.items():          # Revit 'Family' ElementId of a view = lowest-id DBViewType of its system family (2024 Structural: 3D 33788, Schedule 33789, Sheet 33790, Drafting 33785 match the Revit export)
        if r_['class'] == 'DBViewType' and isinstance(k_, int):
            fi_ = r_['fields'].get('m_systemFamilyIdx')
            if fi_ not in _vf_first or k_ < _vf_first[fi_]: _vf_first[fi_] = k_
    try:                                                              # view Family / Type strings (GT ids -1139999 Family, -1012109 plural, -1139997 Type, -1139998 'Family: Type', -1012106 'Plurals (Type)'): from the view type's m_systemFamilyIdx
        for eid_, o_ in out.items():
            c_ = o_['class']
            if not (c_.startswith('DBView') or c_ in ('PanelScheduleView', 'View3d') or (c_ == 'Viewport' and not os.environ.get('RVT_NOVPFAM'))) or (c_ == 'DBViewAnonDrafting' and isinstance(o_['params'].get('Family'), str)): continue          # viewports / anonymous drafting views already carry the stored strings
            v_ = eid_
            if c_ == 'Viewport':
                v_ = recs[eid_]['fields'].get('m_dbViewId'); v_ = int(v_) if v_ not in _INVALID else None
                if v_ not in out: continue
            tid_ = recs[v_]['fields'].get('m_dbViewTypeId')
            tid_ = int(tid_) if tid_ not in _INVALID else None
            if tid_ is None and c_ == 'DBViewSection':                  # sections/elevations carry the type id only as the 'Type Id' parameter
                t2_ = o_['params'].get('Type Id'); tid_ = t2_ if isinstance(t2_, int) else None
            if not isinstance(tid_, int) or tid_ not in recs or recs[tid_]['class'] not in ('DBViewType', 'DBViewTypeAreaPlan'): continue
            fam_ = _VIEW_FAMILY.get(recs[tid_]['fields'].get('m_systemFamilyIdx'))
            tn_ = out.get(tid_, {}).get('params', {}).get('Name')
            if not isinstance(tn_, str): tn_ = out.get(tid_, {}).get('params', {}).get('Type Name')
            if not isinstance(tn_, str): tn_ = _VIEW_TYPE_DEFAULT.get(recs[tid_]['fields'].get('m_systemFamilyIdx'))          # the type's own name is not in the record: the system default name (custom-named view types stay unresolved)
            if not fam_: continue
            pl_ = fam_ + 's'; pp_ = o_['params']
            if 'Family|ElementId' not in pp_ and recs[tid_]['fields'].get('m_systemFamilyIdx') in _vf_first and not os.environ.get('RVT_NOVPFAM'): pp_['Family|ElementId'] = _vf_first[recs[tid_]['fields'].get('m_systemFamilyIdx')]
            if 'Type|ElementId' not in pp_ and not os.environ.get('RVT_NOVPFAM') and (c_ != 'Viewport' or isinstance(pp_.get('Type Id'), int)): pp_['Type|ElementId'] = pp_['Type Id'] if (c_ == 'Viewport' and isinstance(pp_.get('Type Id'), int)) else tid_          # Revit: 'Type' ElementId of a view = its view type (the name string lives under the String-keyed Type)
            if any(isinstance(pp_.get(k_), str) and not k_.endswith(('-1139999', '-1012109', '-1139997', '-1139998', '-1012106')) for k_ in ('Family and Type', 'Family and Type|String')): continue          # a stored string (viewports, drafting views) is already right
            pp_['Family|String|-1139999'] = fam_; pp_['Family|String|-1012109'] = pl_
            if isinstance(tn_, str):
                pp_['Type|String|-1139997'] = tn_; pp_['Family and Type|String|-1139998'] = fam_ + ': ' + tn_; pp_['Family and Type|String|-1012106'] = pl_ if tn_ == fam_ else '%s (%s)' % (pl_, tn_)
    except Exception as ex_:
        if os.environ.get('RVT_DEBUG'): print('viewfam error', repr(ex_))
    if not os.environ.get('RVT_NOVIEWCLIP'):
        try:
            import rvt_viewdisp as VD
            for ve_, cl_ in VD.view_clip(path).items():          # section / elevation depth + crop (rvt_viewdisp.view_clip, verified 2020-2025)
                for t_ in (ve_, cl_.get('viewer')):
                    if t_ in out:
                        pp_ = out[t_]['params']
                        if cl_.get('far_clipping') is not None: _setp(pp_, 'Far Clipping', 'Integer', cl_['far_clipping'])
                        if cl_.get('far_clip_offset') is not None: _setp(pp_, 'Far Clip Offset', 'Double', cl_['far_clip_offset'])
                        if cl_.get('crop_active') is not None: _setp(pp_, 'Crop View', 'Integer', cl_['crop_active'])
        except Exception: pass
    if not os.environ.get('RVT_NOCROPVIS'):          # Crop Region Visible (-1005091) = bit 2 of the viewer's m_viewerFlags: 125/125 (2021, 2022 rst_basic; 2024, 2026 Structural), on the viewer, its view and the section mark
        try:
            for e_, o_ in out.items():
                f_ = recs[e_]['fields']; vf_ = f_.get('m_viewerFlags')
                if vf_ is None and f_.get('m_viewerId') not in (None,) + tuple(_INVALID):
                    try: vf_ = recs.get(int(f_['m_viewerId']), {}).get('fields', {}).get('m_viewerFlags')
                    except Exception: vf_ = None
                if isinstance(vf_, int) and not isinstance(vf_, bool): _setp(o_['params'], 'Crop Region Visible', 'Integer', (vf_ >> 2) & 1)
        except Exception as ex_:
            if os.environ.get('RVT_DEBUG'): print('cropvis error', repr(ex_))
    _thermal_params(out, recs); _material_type(out, recs)
    if _yr_ >= 2026 and not os.environ.get('RVT_NOSTEELWT'): _steel_weight_params(out)
    if not os.environ.get('RVT_NOFLOORELEV'): _floor_elev_params(out, recs)
    if not os.environ.get('RVT_NOSURVEY'): _survey_elev_params(out, recs)
    if not os.environ.get('RVT_NOANCROT'): _analytical_column_rotation(out, recs)
    if not os.environ.get('RVT_NOTAGANGLE'): _tag_angle(out, recs)
    if not os.environ.get('RVT_NOSYSCLASS'):          # system types: the classification is the English enum name, not the (localised) type name (Precast templates 60-72: 36 values were 'Supply Air' in Chinese / Czech)
        for e_, o_ in out.items():
            if o_['class'] in ('RbsHvacSystemType', 'RbsPipingSystemType') and e_ in recs:
                cl_ = _SYSCLASS.get(recs[e_]['fields'].get('m_basicSystemType'))
                if cl_: _setp(o_['params'], 'System Classification', 'String', cl_)
    if not os.environ.get('RVT_NOVSLOPE'):          # vertical runs: Revit reports the slope positive whichever way the run points (Snowdon Plumbing 2026: all pipe slopes positive, 108 sign flips of 3051 before)
        for o_ in out.values():
            if o_['class'] in ('RbsPipeCurve', 'RbsDuctCurve', 'RbsConduitCurve', 'RbsFlexPipeCurve', 'RbsFlexDuctCurve', 'SegmentCenterLine', 'CableTray'):
                for k_ in [k_ for k_ in o_['params'] if k_.split('|')[0] == 'Slope']:
                    v_ = o_['params'][k_]
                    if isinstance(v_, float) and v_ < 0: o_['params'][k_] = -v_          # MEP runs: Revit's Slope is never negative (the 2020-2026 corpus has 0 negative pipe / duct slopes among ~12,000)
    if not os.environ.get('RVT_NOFLOORSLOPE'):          # Floor Slope = tan(m_angle) of the sketch line with m_definingCurve == 1 (VarSketch.m_curveObjIdxMap); 0 when none. 2024/2026 Structural 29 of 31 floors, 0 counterexamples in 2020-2022 Floors/Ceilings (2 sloped floors with no defining line stay wrong)
        import re as _re_
        for vs_, vr_ in recs.items():
            vf_ = vr_['fields']
            if 'm_curveObjIdxMap' not in vf_ or 'm_userId' not in vf_: continue
            m_ = _re_.search(r'(\d+)', str(vf_.get('m_userId')))
            o_ = out.get(int(m_.group(1))) if m_ else None
            if not o_ or o_['class'] != 'Floor': continue
            ang_ = []; fb_ = []
            for it_ in vf_.get('m_curveObjIdxMap') or []:
                try: ce_ = int(_re_.search(r'(\d+)', str(it_['first'])).group(1))
                except Exception: continue
                cd_ = (recs.get(ce_) or {}).get('fields', {}).get('m_data')
                ud_ = (cd_.get('m_oUserData') or {}) if isinstance(cd_, dict) else {}
                ud_ = ud_.get('obj', ud_) if isinstance(ud_, dict) else {}
                if isinstance(ud_, dict) and ud_.get('m_definingCurve') == 1 and isinstance(ud_.get('m_angle'), float): ang_.append(ud_['m_angle'])
                if isinstance(ud_, dict) and 'm_projectionType' in ud_ and ud_.get('m_bDirectionEdge') == 0: fb_.append(ud_.get('m_angle'))
            if not ang_:          # slope given by the boundary lines themselves (floors 0.03 and 0.12 on 2024 Structural): all boundary lines share one angle; 0.08314123188844122 (= atan 1/12) is the unset default and means flat
                v_ = {round(a_, 9) for a_ in fb_ if isinstance(a_, float) and abs(a_ - 0.08314123188844122) > 1e-12}
                if len(v_) == 1 and len(fb_) >= 3 and abs(next(iter(v_))) > 1e-9 and all(isinstance(a_, float) and abs(a_ - next(iter(v_))) < 1e-8 or (isinstance(a_, float) and abs(a_ - 0.08314123188844122) < 1e-12 and False) for a_ in fb_): ang_ = [next(iter(v_))]
            if any(k_.split('|')[0] == 'Slope' for k_ in o_['params']) or not o_['params']: _setp(o_['params'], 'Slope', 'Double', math.tan(ang_[0]) if ang_ else 0.0)
    if not os.environ.get('RVT_NOBEAMSLOPE'):          # sketch lines of a 3D (m_b3D == 1) JoistSystem/BeamSystem report Defines Beam System Slope = 1 (11 GT files 2020-2026: 0 missed; Snowdon 2024-2026 one extra direction-edge line per file)
        import re as _re2_
        for vs_, vr_ in recs.items():
            vf_ = vr_['fields']
            if 'm_curveObjIdxMap' not in vf_ or 'm_userId' not in vf_: continue
            m_ = _re2_.search(r'(\d+)', str(vf_.get('m_userId')))
            ow_ = recs.get(int(m_.group(1))) if m_ else None
            if not ow_ or ow_.get('class') not in ('JoistSystem', 'BeamSystem') or ow_['fields'].get('m_b3D') != 1: continue
            for it_ in vf_.get('m_curveObjIdxMap') or []:
                try: ce_ = int(_re2_.search(r'(\d+)', str(it_['first'])).group(1))
                except Exception: continue
                o_ = out.get(ce_)
                if o_ and o_['class'] == 'CurveElem': _setp(o_['params'], 'Defines Beam System Slope', 'Integer', 1)
    if not os.environ.get('RVT_NOJOISTSPACING'):          # JoistSystem Centerline Spacing: layout rule 1 = m_spacing (16 of 16 on 2024 Structural); rule 3 = largest gap between the held beams measured across the first beam (57 of 59; the shorter gaps are edge/extra beams)
        for e_, o_ in out.items():
            if o_['class'] != 'JoistSystem' or e_ not in recs or any(k_.split('|')[0] == 'Centerline Spacing' for k_ in o_['params']): continue
            f_ = recs[e_]['fields']; rule_ = f_.get('m_layoutRule')
            if _CUR_YR[0] >= 2026 and f_.get('m_b3D') in (0, 1) and not os.environ.get('RVT_NONONPLANAR') and not any(k_.split('|')[0] == 'Non-planar' for k_ in o_['params']): _setp(o_['params'], 'Non-planar', 'Integer', f_['m_b3D'])          # 2026 only (parameter absent from 2020-2025 exports): 76 of 76 on Snowdon Structural
            if rule_ == 1 and isinstance(f_.get('m_spacing'), float): _setp(o_['params'], 'Centerline Spacing', 'Double', f_['m_spacing'])
            elif rule_ == 3:
                try:
                    hb_ = f_.get('m_heldBeams') or []
                    pts_ = [b_['m_ends'][0] for b_ in hb_ if b_.get('m_ends')]
                    a_, b2_ = hb_[0]['m_ends'][0], hb_[0]['m_ends'][1]
                    dx_, dy_ = b2_[0] - a_[0], b2_[1] - a_[1]; L_ = math.hypot(dx_, dy_)
                    if L_ > 1e-9:
                        pr_ = sorted(p_[0] * (-dy_ / L_) + p_[1] * (dx_ / L_) for p_ in pts_)
                        g_ = [y_ - x_ for x_, y_ in zip(pr_, pr_[1:]) if y_ - x_ > 1e-6]
                        if g_: _setp(o_['params'], 'Centerline Spacing', 'Double', max(g_))
                except Exception: pass
    if _CUR_YR[0] >= 2026 and not os.environ.get('RVT_NOSHAPENAME'):          # RebarShape 2026 export: Shape Name = Type Name, Rotation At Start/End = Hook Rotation At Start/End (42 of 42 on Snowdon Structural; parameters absent from older exports)
        for o_ in out.values():
            if o_['class'] != 'RebarShape': continue
            pp_ = o_['params']
            if isinstance(pp_.get('Type Name'), str) and not any(k_.split('|')[0] == 'Shape Name' for k_ in pp_): _setp(pp_, 'Shape Name', 'String', pp_['Type Name'])
            try:          # Type At Start / End = the first / second element id of the shape's family type table (42 of 42), -1 when the table is empty
                tt_ = recs[next(e_ for e_, oo_ in out.items() if oo_ is o_)]['fields'].get('m_oFamilyTypeTable') or {}; tt_ = tt_.get('obj', tt_) if isinstance(tt_, dict) else {}
                ps_ = [int(re.search(r'\((\d+)\)', str(q_.get('m_elemId'))).group(1)) for q_ in tt_['m_pairs'][0]['params']['m_params']]
            except Exception: ps_ = []
            for n_, i_ in (('Type At Start', 0), ('Type At End', 1)):
                if not any(kk_.split('|')[0] == n_ for kk_ in pp_): _setp(pp_, n_, 'ElementId', ps_[i_] if len(ps_) > i_ and ps_[i_] < 1 << 40 else -1)
            for n_, k_ in (('Rotation At Start', 'Hook Rotation At Start'), ('Rotation At End', 'Hook Rotation At End')):
                if isinstance(pp_.get(k_), float) and not any(kk_.split('|')[0] == n_ for kk_ in pp_): _setp(pp_, n_, 'Double', pp_[k_])
    if _CUR_YR[0] >= 2026 and not os.environ.get('RVT_NOSHEET26'):          # 2026 export: a view that is on no sheet reports Sheet Name '---' (DBViewPlan 22, DBViewSection 10, DBView3d 12, DBViewProject, system navigator on Snowdon Structural)
        for o_ in out.values():
            if o_['class'] in ('DBViewPlan', 'DBViewSection', 'DBView3d', 'DBViewProject', 'RbsDbViewSystemNavigator') and not any(k_.split('|')[0] == 'Sheet Name' for k_ in o_['params']): _setp(o_['params'], 'Sheet Name', 'String', '---')
    if not os.environ.get('RVT_NOMATZERO'):          # MaterialElem without a structural asset: Minimum tensile strength / Minimum yield stress = 0 (23 of 23 missing on Snowdon Structural 2024-2026)
        for o_ in out.values():
            if o_['class'] != 'MaterialElem': continue
            for n_ in ('Minimum tensile strength', 'Minimum yield stress'):
                if not any(k_.split('|')[0] == n_ for k_ in o_['params']): _setp(o_['params'], n_, 'Double', 0.0)
    if not os.environ.get('RVT_NOFAMNAME'):          # Family Name of classes that carry ONE value in every Revit export that lists it (family_name_const.json, built by build_family_name_const.py from the GT of 66 exports, classes seen in >= 2 files; leave-one-out on 2026/2024 Structural: 161/427 and 160/410 of the missing values, 0 wrong)
        try: _fn_ = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'family_name_const.json')))
        except Exception: _fn_ = {}
        for o_ in out.values():
            v_ = _fn_.get(o_['class'])
            if v_ is not None and not any(k_.split('|')[0] == 'Family Name' for k_ in o_['params']): _setp(o_['params'], 'Family Name', 'String', v_)
        try: _fe_ = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'family_name_enum.json')))          # classes whose Family Name follows one stored enum field (build_family_name_enum.py; 0 conflicts over every GT file with the class)
        except Exception: _fe_ = {}
        for e_, o_ in out.items():
            sp_ = _fe_.get(o_['class'])
            if sp_ and e_ in recs and not any(k_.split('|')[0] == 'Family Name' for k_ in o_['params']):
                if 'path' in sp_:
                    v_ = recs[e_]['fields']
                    try:
                        for pk_ in sp_['path']: v_ = v_[pk_]
                    except Exception: v_ = None
                else: v_ = recs[e_]['fields'].get(sp_['field'])
                m_ = re.search(r'^EID\((\d+)\)$', str(v_))
                k_ = str(int(m_.group(1)) - (1 << 64) if m_ and int(m_.group(1)) >= 1 << 63 else (int(m_.group(1)) if m_ else v_))
                if k_ in sp_['map']: _setp(o_['params'], 'Family Name', 'String', sp_['map'][k_])
    if not os.environ.get('RVT_NOTEXTALIGN'):        # TextNote Horizontal Align: m_flags & 0x1C0 (bit6 left 64, bit7 center 128, bit8 right 256; the low-2-bit variant failed on 2020 rst_advanced) (c7x-rvtread 162)
        for e_, o_ in out.items():
            if o_['class'] == 'TextNote' and e_ in recs and 'Horizontal Align|Integer' not in o_['params']:
                f_ = recs[e_]['fields'].get('m_flags')
                if isinstance(f_, int) and not isinstance(f_, bool) and (f_ & 0x1C0) in (64, 128, 256): _setp(o_['params'], 'Horizontal Align', 'Integer', f_ & 0x1C0)
    if not os.environ.get('RVT_NOREFPLANESUB'):      # RefPlane Subcategory = m_subcategoryId, -1 means the built-in Reference Planes subcategory -2000530 (134/134 on 2024 Facades, 16/16 2026 Structural; c7x-rvtread 164)
        for e_, o_ in out.items():
            if o_['class'] == 'RefPlane' and e_ in recs and 'Subcategory|ElementId' not in o_['params']:
                try: v_ = int(recs[e_]['fields'].get('m_subcategoryId'))
                except Exception: continue
                if v_ >= 1 << 63: v_ -= 1 << 64
                _setp(o_['params'], 'Subcategory', 'ElementId', v_ if v_ > 0 else (-2000530 if v_ == -1 else v_))
    if not os.environ.get('RVT_NODUCTFAM'):          # AbsDuctType Family Name from which default MultiShape transitions exist: rect<->oval only = Rectangular, oval<->round only = Round, both = Oval; no answer when neither (0 wrong, c7x-rvtread 160)
        for e_, o_ in out.items():
            if o_['class'] == 'AbsDuctType' and e_ in recs and 'Family Name|String' not in o_['params']:
                f_ = recs[e_]['fields']
                def _set(n_):
                    try: return int(f_.get(n_)) not in (-1, (1 << 64) - 1)
                    except Exception: return False
                r_ = {(True, True): 'Oval Duct', (True, False): 'Rectangular Duct', (False, True): 'Round Duct'}.get((_set('m_idDefaultMultiShapeRectToOval'), _set('m_idDefaultMultiShapeOvalToRound')))
                if r_: _setp(o_['params'], 'Family Name', 'String', r_)
    if not os.environ.get('RVT_NOTILENAME'):         # TilePatternType Type Name from m_oTilePattern.m_revitPatternId (built-in pattern index 0..16; 17 ids, 0 conflicts over 42 GT files; c7x-rvtread 165)
        _TN_ = ['_No Pattern', 'Rectangle', 'Triangle (bent)', 'Rhomboid', 'Hexagon', '1/2 Step', '1/3 Step', 'Triangle Checkerboard (bent)', 'Rectangle Checkerboard', 'Rhomboid Checkerboard', 'Triangle Step (bent)', 'Arrows', 'Zig Zag', 'Octagon', 'Octagon Rotate', 'Triangle (flat)', 'Triangle Checkerboard (flat)']
        for e_, o_ in out.items():
            if o_['class'] == 'TilePatternType' and e_ in recs and 'Type Name|String' not in o_['params']:
                try: i_ = int(recs[e_]['fields']['m_oTilePattern']['obj']['m_revitPatternId'])
                except Exception: continue
                if 0 <= i_ < len(_TN_): _setp(o_['params'], 'Type Name', 'String', _TN_[i_])
    _circuit_params(out, recs); _wire_params(out, recs); _fi_circuit_params(out, recs); _fi_system_params(out, recs); _hub_params(out, recs, _file_year(path))
    # round ducts (type Family Name 'Round Duct'): Area = pi d L and a Diameter, not the rectangular 2 (w + h) L
    for o_ in out.values():
        if o_['class'] != 'RbsDuctCurve': continue
        p_ = o_['params']; t_ = p_.get('Type Id'); fn_ = (out.get(t_) or {}).get('params', {}).get('Family Name') if isinstance(t_, int) else None
        if isinstance(fn_, str) and 'Round' in fn_ and isinstance(p_.get('Width'), float) and isinstance(p_.get('Length'), float):
            p_['Diameter'] = p_['Width']; p_['Area'] = math.pi * p_['Width'] * p_['Length']
    # RebarInSystem (area reinforcement members): bars decoded by rvt_rebar.area_reinforcement_bars (Bar Length, Quantity, Spacing exact on rst_basic 2020; Layout Rule 2)
    ris_ = collections.defaultdict(list)
    for e_, o_ in out.items():
        if o_['class'] == 'RebarInSystem':
            sid_ = recs[e_]['fields'].get('m_systemId')
            if sid_ is not None: ris_[_sid(sid_)].append(e_)
    if ris_ and not os.environ.get('RVT_NORIS'):
        try: import rvt_rebar as RB
        except Exception: RB = None
        for sid_, mem_ in ris_.items():
            try: res_ = RB.area_reinforcement_bars(path, sid_) if RB else None
            except Exception: res_ = None
            for e_ in mem_:
                v_ = (res_ or {}).get(e_)
                if not v_ or not v_.get('bars'): continue
                bars_ = v_['bars']; ln_ = [sum(math.dist(c['p0'], c['p1']) for c in b_ if c.get('type') == 'line') for b_ in bars_]
                rsa_ = None if os.environ.get('RVT_NOREBARROUND') else _rebar_total_rounding(recs)
                p_ = out[e_]['params']
                _setp(p_, 'Bar Length', 'Double', ln_[0]); _setp(p_, 'Quantity', 'Integer', len(bars_)); _setp(p_, 'Total Bar Length', 'Double', float(sum((math.floor(l_ / rsa_ + 0.5) * rsa_) if rsa_ else l_ for l_ in ln_))); _setp(p_, 'Layout Rule', 'Integer', 0 if len(bars_) == 1 else 2)          # a single bar is Layout Rule 0 (Single): gt4 rst_basic 2020-2023, 44 of 44 with Quantity 1 are 0 and 180 of 180 with more bars are 2
                _setp(p_, 'Spacing', 'Double', math.dist(bars_[0][0]['p0'], bars_[1][0]['p0']) if len(bars_) > 1 else 0.0)
                if isinstance(v_.get('diameter'), float): _setp(p_, 'Reinforcement Volume', 'Double', p_['Total Bar Length|Double'] * math.pi * (v_['diameter'] / 2) ** 2)
    for o_ in out.values():                                          # rebar: volume = total bar length x bar cross-section (Bar Diameter follows from the bar type by the learned rules)
        if o_['class'] != 'Rebar': continue
        p_ = o_['params']; t_ = p_.get('Total Bar Length|Double'); bd_ = next((v_ for k_, v_ in p_.items() if k_.split('|')[0] == 'Bar Diameter' and isinstance(v_, float)), None)
        if isinstance(t_, float) and bd_ is not None:
            for nm_ in ('Reinforcement Volume', 'Estimated Reinforcement Volume'): _setp(p_, nm_, 'Double', t_ * math.pi * (bd_ / 2) ** 2)
    _OC = {-2000011: 'Walls', -2000032: 'Floors', -2000035: 'Roofs', -2000038: 'Ceilings', -2000023: 'Doors', -2000014: 'Windows', -2000120: 'Stairs', -2000100: 'Columns', -2001300: 'Structural Foundations', -2001320: 'Structural Framing', -2001330: 'Structural Columns'}
    for e_, o_ in out.items():                                       # loads (LineLoad / AreaLoad / PointLoad): Nature = the load case's m_natureId (rst_basic: 35 line loads + 5 area loads per file were -1)
        if not o_['class'].endswith('Load'): continue
        try:
            lc_ = recs[e_]['fields'].get('m_loadCaseId'); nat_ = recs[_sid(lc_)]['fields'].get('m_natureId') if lc_ is not None else None
            if nat_ is not None and _sid(nat_) in recs and recs[_sid(nat_)]['class'] == 'LoadNatureElem': o_['params']['Nature'] = o_['params']['Nature|ElementId'] = _sid(nat_)
        except Exception: pass
    for o_ in out.values():                                          # Viewport: Family (-1002051) is the viewport's own stored type id (324 / 1441530 ...); the view-kind id written for Viewer / DBView views must not replace it (19 wrong per rst_basic file)
        if o_['class'] != 'Viewport': continue
        v_ = o_['params'].get('Family')
        if isinstance(v_, int) and not isinstance(v_, bool) and o_['params'].get('Family|ElementId') != v_: o_['params']['Family|ElementId'] = v_
    for o_ in out.values():                                          # DPart: Original Category is two parameters (String name -1001125, ElementId -1001140); the reader had the unsigned id under the bare name (45 per rst_basic file wrong; gt4: Walls 180/180, Floors 3/3)
        if o_['class'] != 'DPart': continue
        v_ = o_['params'].get('Original Category')
        if isinstance(v_, int) and not isinstance(v_, bool):
            v_ = v_ - (1 << 32) if v_ >= (1 << 31) else v_
            o_['params']['Original Category|ElementId'] = v_
            if v_ in _OC: o_['params']['Original Category|String'] = _OC[v_]; o_['params']['Original Category'] = _OC[v_]
    for o_ in out.values():                                          # Family.Host (hosting behaviour): 0 for 91% of families (63 of 69 in rst_basic / Snowdon Structural); the hosted ones are not identified yet
        if o_['class'] == 'Family' and not any(k.split('|')[0] == 'Host' and '|Integer' in k for k in o_['params']): o_['params']['Host|Integer'] = 0
    for o_ in out.values():                                          # MEP fittings: Maximum / Minimum Size = largest / smallest round connector diameter named in the Size string
        if o_['class'] != 'FamilyInstance': continue
        sz_ = o_['params'].get('Size')
        if not isinstance(sz_, str) or 'ø' not in sz_: continue
        parts_ = sz_.split('-')
        m_ = [re.fullmatch(r'\s*(\d+(?:\.\d+)?)\s*(mm|")ø\s*', t) for t in parts_]
        if not all(m_): continue
        ds_ = [float(m.group(1)) / 304.8 if m.group(2) == 'mm' else float(m.group(1)) / 12 for m in m_]
        _setp(o_['params'], 'Maximum Size', 'Double', max(ds_)); _setp(o_['params'], 'Minimum Size', 'Double', min(ds_))
    for o_ in out.values():                                          # pipes: wall thickness = (outside - inside diameter) / 2
        if o_['class'] != 'RbsPipeCurve': continue
        p_ = o_['params']; od_, id_ = p_.get('Outside Diameter'), p_.get('Inside Diameter')
        if isinstance(od_, float) and isinstance(id_, float): p_['Wall Thickness'] = (od_ - id_) / 2
    # pipes / ducts / conduits: the cell's m_systemId names the MEP system element: System Name = the system's name, System Classification from its system type
    for e_, o_ in out.items():
        if not o_['class'].startswith('Rbs') or not o_['class'].endswith('Curve'): continue
        sid_ = None
        for c_ in ((recs[e_]['fields'].get('m_cellList') or {}).get('obj') or {}).get('m_cells') or []:
            v_ = (c_.get('obj') or {}).get('m_systemId') if isinstance(c_, dict) else None
            if v_ is not None and _sid(v_) in out and out[_sid(v_)]['class'].startswith('Rbs'): sid_ = _sid(v_); break
        if sid_ is None: continue
        sp_ = out[sid_]['params']; p_ = o_['params']
        if isinstance(sp_.get('System Name'), str) and not any(k_.split('|')[0] == 'System Name' for k_ in p_): _setp(p_, 'System Name', 'String', sp_['System Name'])
        t_ = sp_.get('Type Id')
        if isinstance(t_, int) and t_ in out:
            sc_ = out[t_]['params'].get('System Classification')
            if isinstance(sc_, str) and not any(k_.split('|')[0] == 'System Classification' for k_ in p_): _setp(p_, 'System Classification', 'String', sc_)
    # pipes: Invert Elevation = reference level elevation + the inside bottom of the lowest end (outer Bottom Elevation + wall thickness for horizontal / sloped pipes, the lowest end itself for vertical ones); rme_basic 2020: 513756 47.105 = 35.761 + 11.335 + 0.0087
    for e_, o_ in out.items():
        if o_['class'] != 'RbsPipeCurve': continue
        p_ = o_['params']; bot_, top_, od_ = p_.get('Bottom Elevation'), p_.get('Top Elevation'), p_.get('Outside Diameter')
        rl_ = p_.get('Reference Level|ElementId', p_.get('Reference Level'))
        if not all(isinstance(v_, float) for v_ in (bot_, top_, od_)) or not isinstance(rl_, int) or rl_ not in lv: continue
        wt_ = p_.get('Wall Thickness') if isinstance(p_.get('Wall Thickness'), float) else 0.0
        vert_ = abs((top_ - bot_) - od_) > 1e-6 and (top_ - bot_) > 1.5 * od_
        _setp(p_, 'Invert Elevation', 'Double', lv[rl_] + bot_ + (0.0 if vert_ else wt_))
    # pipes: Fixture Units = the demand stored in the pipe's own connector modifiers (m_dDemand; 88 of 88 sanitary pipes exact on rme_basic 2020); other pipes carry 0 and Revit reports none
    for e_, o_ in out.items():
        if o_['class'] != 'RbsPipeCurve': continue
        dem_ = []
        for cn_ in (((recs[e_]['fields'].get('m_pConnectorManager') or {}).get('obj') or {}).get('m_connPtrArray') or []):
            for m_ in ((cn_.get('obj') or {}).get('m_modifiers') or []) if isinstance(cn_, dict) else []:
                mo_ = (m_.get('obj') or {}) if isinstance(m_, dict) else {}
                if isinstance(mo_.get('m_dDemand'), float): dem_.append(mo_['m_dDemand'])
        if dem_ and (max(dem_) > 0 or o_['params'].get('System Classification') == 'Sanitary'): _setp(o_['params'], 'Fixture Units', 'Double', max(dem_))
    # MEP system sections: a system (RbsHvacSystem / RbsPipingSystem) lists its members per section (m_rgSections[].m_rgSection[].m_id); the member's Section is the section it belongs to
    # (an element shared by several sections: the section where it is the second end, else the first end; measured 1020 of 1036 on rme_basic) and its System Name the system's m_strName
    sec_ = collections.defaultdict(list)
    for e_, r_ in recs.items():
        if r_['class'] not in ('RbsHvacSystem', 'RbsPipingSystem') or e_ not in out: continue
        nm_ = r_['fields'].get('m_strName')
        for s_ in r_['fields'].get('m_rgSections') or []:
            o_ = (s_ or {}).get('obj') if isinstance(s_, dict) else None
            if not isinstance(o_, dict): continue
            ce_ = [_sid(c_['m_id']) for c_ in (o_.get('m_connEnds') or [])]
            for m_ in o_.get('m_rgSection') or []:
                sec_[_sid(m_['m_id'])].append((o_.get('m_nSection'), ce_, nm_ if isinstance(nm_, str) and nm_ else out[e_]['params'].get('System Name')))
    for m_, L_ in sec_.items():
        if m_ not in out: continue
        c1 = [l[0] for l in L_ if len(l[1]) > 1 and l[1][1] == m_]; c0 = [l[0] for l in L_ if l[1] and l[1][0] == m_]
        sel_ = max(c1) if c1 else (min(c0) if c0 else min(l[0] for l in L_))
        p_ = out[m_]['params']
        if isinstance(sel_, int): _setp(p_, 'Section', 'Integer', sel_)
        nm_ = next((l[2] for l in L_ if l[0] == sel_ and l[2]), None)
        if isinstance(nm_, str) and not any(k_.split('|')[0] == 'System Name' for k_ in p_): _setp(p_, 'System Name', 'String', nm_)
    # centre-line sub-elements of pipes/ducts (SegmentCenterLine, m_OwnerId) carry their run's end elevations and Area
    for e_, o_ in out.items():
        if not o_['class'].endswith('CenterLine') or o_['class'] == 'CurveElem': continue
        ow = recs[e_]['fields'].get('m_OwnerId'); ow = int(ow) if ow is not None else None
        if ow in out:
            INH = ('Reference Level', 'Material', 'Level', 'System Type', 'Diameter', 'System Classification', 'System Name')      # a centre line reports its owner's values (measured identical on 3k Snowdon Plumbing centre lines)
            for k_ in [k for k in o_['params'] if k.split('|')[0] in INH and any(kk.split('|')[0] == k.split('|')[0] for kk in out[ow]['params'])]: del o_['params'][k_]
            for k_, v_ in out[ow]['params'].items():
                if k_.split('|')[0] in INH: o_['params'][k_] = v_
            for k_, v_ in out[ow]['params'].items():
                if k_.split('|')[0] in ('Area', 'Slope', 'Additional Flow', 'Loss Coefficient') or (k_.split('|')[0] == 'Relative Roughness' and out[ow]['class'] in ('RbsDuctCurve', 'RbsFlexDuctCurve')): o_['params'] = {kk: vv for kk, vv in o_['params'].items() if kk.split('|')[0] != k_.split('|')[0]}; o_['params'][k_] = v_          # the centre line's own Area slot is stale for round ducts: the owner run's value
                elif (' End ' in k_ and 'Elevation' in k_) or k_.split('|')[0] in ('Wall Thickness', 'OffsetWidth', 'OffsetHeight', 'Takeoff Length', 'Takeoff Length Projection', 'Top Elevation', 'Bottom Elevation', 'Middle Elevation', 'Invert Elevation', 'Fixture Units'): o_['params'].setdefault(k_, v_)
    # OmniClass Title follows from the OmniClass Number (standard table; omniclass_titles.json holds the 73 numbers seen in the corpus, one title each)
    try: _OT = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'omniclass_titles.json')))
    except Exception: _OT = {}
    for o_ in out.values():
        p_ = o_['params']; n_ = p_.get('OmniClass Number')
        if isinstance(n_, str) and n_ in _OT and not p_.get('OmniClass Title'): _setp(p_, 'OmniClass Title', 'String', _OT[n_])
    # duct fitting families (formula parameters): OffsetWidth = Width1 / 2, OffsetHeight = Height1 / 2 (rme_basic 2020: 393414 .738 = 1.476 / 2, .779 = 1.558 / 2; 393568 .410 = .820 / 2)
    for o_ in out.values():
        if o_['class'] != 'FamilyInstance' or o_['params'].get('Category|ElementId') != -2008010: continue
        p_ = o_['params']
        for nm_, src_ in (('OffsetWidth', 'Width1'), ('OffsetHeight', 'Height1')):
            v_ = p_.get(src_ + '|Double', p_.get(src_))
            if not isinstance(v_, float): v_ = p_.get('Diameter|Double', p_.get('Diameter'))          # round fittings: half the diameter
            if isinstance(v_, float) and not any(k_.split('|')[0] == nm_ for k_ in p_): _setp(p_, nm_, 'Double', v_ / 2)
    # Type IfcGUID: an instance carries its type's IfcGUID, a type element its own (both = ifcguid.from_unique(UniqueId) unless an IFC GUID is stored)
    for o_ in out.values():
        p_ = o_['params']
        if 'Type IfcGUID' in p_: continue
        t_ = p_.get('Type Id')
        if isinstance(t_, int) and t_ in out and out[t_]['params'].get('IfcGUID'): p_['Type IfcGUID'] = out[t_]['params']['IfcGUID']
        elif t_ is None and p_.get('IfcGUID'): p_['Type IfcGUID'] = p_['IfcGUID']
    # Type (String) = the type's Type Name: OFF by default (measured worse on Commercial + Snowdon Structural 2024, 2026-10-15); RVT_TYPESTR=1 enables
    for o_ in out.values():
        p_ = o_['params']; t_ = p_.get('Type Id')
        if not os.environ.get('RVT_TYPESTR') or 'Type|String' in p_ or not isinstance(t_, int) or t_ not in out: continue
        tn_ = out[t_]['params'].get('Type Name')
        if isinstance(tn_, str) and tn_: _setp(p_, 'Type', 'String', tn_)
    # 'Level' is both a String (level name) and an ElementId parameter (rooms): the id follows from the name when exactly one Level carries it
    lvn = collections.defaultdict(list)
    for e_, o_ in out.items():
        if o_['class'] == 'Level' and o_['params'].get('Name'): lvn[o_['params']['Name']].append(e_)
    for o_ in out.values():
        v_ = o_['params'].get('Level')
        if isinstance(v_, str) and 'Level|ElementId' not in o_['params'] and len(lvn.get(v_, ())) == 1: o_['params']['Level|ElementId'] = lvn[v_][0]
    return out

_DEFAULT_PARAMS = {('SketchGrid', 'Work Plane Grid Spacing', 'Double'): -1.0, ('SWall', 'Location Line Offset', 'Double'): 0.0, ('WallSweep', 'Offset From Level', 'Double'): 0.0,
                   ('RoomElem', 'Actual Power Load per area', 'Double'): 0.0, ('RoomElem', 'Actual Lighting Load per area', 'Double'): 0.0, ('RoomElem', 'Calculated Heating Load per area', 'Double'): 0.0, ('RoomElem', 'Calculated Cooling Load per area', 'Double'): 0.0, ('RoomElem', 'Calculated Supply Airflow per area', 'Double'): 0.0, ('RoomElem', 'Occupancy Unit', 'Integer'): 0,
                   ('FamilySymbol', 'Analytic Construction', 'String'): '<None>', ('FamilySymbol', 'CWFU', 'Double'): 0.0, ('FamilySymbol', 'WFU', 'Double'): 0.0, ('FamilySymbol', 'HWFU', 'Double'): 0.0, ('FamilySymbol', 'Apparent Load', 'Double'): 0.0}

try: _ASSEMBLY_DESC = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assembly_desc.json')))
except Exception: _ASSEMBLY_DESC = {}

_CONST_FORCE = set()
_CONST_PARAMS = {('RbsWireCurve', 'Export to IFC', 'Integer'): 0, ('SpotElevation', 'Display Elevations', 'Integer'): 1,
                 ('DuctFittingCenterLine', 'Lining Thickness', 'Double'): 0.0, ('DuctFittingCenterLine', 'Insulation Thickness', 'Double'): 0.0, ('SegmentCenterLine', 'Lining Thickness', 'Double'): 0.0,
                 ('Floor', 'Export to IFC', 'Integer'): 0, ('Viewer3d', 'Parts Visibility', 'Integer'): 1, ('InteriorElevArrow', 'Parts Visibility', 'Integer'): 1,
                 ('SegmentCenterLine', 'Flow', 'Double'): 0.0, ('SegmentCenterLine', 'Velocity', 'Double'): 0.0, ('SegmentCenterLine', 'Friction', 'Double'): 0.0, ('SegmentCenterLine', 'Velocity Pressure', 'Double'): 0.0, ('AngularDim', 'Label', 'ElementId'): -1}

_VIEW_TYPE_DEFAULT = {110: 'Gross Building', 102: '3D View', 104: 'Rendering', 105: 'Schedule', 107: 'Sheet', 108: 'Drafting View', 109: 'Floor Plan', 111: 'Ceiling Plan', 113: 'Detail', 114: 'Building Elevation', 117: 'Legend', 119: 'Graphical Column Schedule', 120: 'Structural Plan'}
_VIEW_FAMILY = {110: 'Area Plan', 102: '3D View', 104: 'Rendering', 105: 'Schedule', 107: 'Sheet', 108: 'Drafting View', 109: 'Floor Plan', 111: 'Ceiling Plan', 112: 'Section', 113: 'Detail View', 114: 'Elevation', 117: 'Legend', 119: 'Graphical Column Schedule', 120: 'Structural Plan'}          # DBViewType.m_systemFamilyIdx -> view family (2020 Commercial + rst_basic, 100 % consistent)

_INVALID = (None, 0xFFFFFFFF, 0xFFFFFFFFFFFFFFFF)
def _rebar_total_rounding(recs):
    """Total bar length rounding step in feet from ReinforcementSettings (display unit 2 = mm, method 0 = nearest), else None."""
    for r in recs.values():
        if r.get('class') != 'ReinforcementSettings': continue
        try:
            cl = (r['fields'].get('m_cellList') or {}).get('obj') or {}
            for c_ in cl.get('m_cells') or []:
                rd = (c_.get('obj') or {}).get('m_roundingData') or {}
                its = rd.get('m_items') or []
                if its and (rd.get('m_displayUnitType') == 2 or str((rd.get('m_unitTypeId') or {}).get('m_typeId', '')).startswith('autodesk.unit.unit:millimeters')):
                    it = its[0].get('obj') or {}
                    if it.get('m_totalLengthRoundingMethod') == 0 and isinstance(it.get('m_totalLengthRounding'), float) and it['m_totalLengthRounding'] > 0:
                        return it['m_totalLengthRounding'] / 304.8
        except Exception: pass
    return None


_CONST_TAB = None
def _const_table():
    global _CONST_TAB
    if _CONST_TAB is None:
        try: _CONST_TAB = json.load(open(os.environ.get('RVT_CONST_FILE') or os.path.join(os.path.dirname(os.path.abspath(__file__)), 'const_params.json')))
        except Exception: _CONST_TAB = {}
    return _CONST_TAB

def _setp(d, nm, stg, v):
    """derived value for parameter name+storage: replaces learned per-parameter-id guesses of the same name and storage"""
    d[nm + '|' + stg] = v
    for k in [k for k in d if k.startswith(nm + '|' + stg + '|')]: del d[k]

_THERMAL_ASSET = 'ec0048162207264ba23504ffc53660d5'       # m_sharedAssetIdMap key of a material's thermal asset (PropertySetElement)

def _thermal_params(out, recs):
    """layered types (m_pCompoundStructure): Thermal Resistance (R) = sum width / conductivity, U = 1/R, Thermal Mass = sum width * density * specific heat of each
    layer material's thermal asset (measured exact on wall types, 2023 Construction template: 9.486 / 144361 vs Revit 9.4859 / 144359.5); Roughness/Absorptance from the type cell"""
    for eid, r in recs.items():
        f = r['fields']
        if eid in out:
            cl_ = ((f.get('m_cellList') or {}).get('obj') or {}).get('m_cells') or []
            for c_ in cl_:
                c_ = c_.get('obj', c_) if isinstance(c_, dict) else {}
                if isinstance(c_.get('m_absorptance'), float): _setp(out[eid]['params'], 'Absorptance', 'Double', c_['m_absorptance'])
                if isinstance(c_.get('m_roughness'), int): _setp(out[eid]['params'], 'Roughness', 'Integer', c_['m_roughness'])
        cs = f.get('m_pCompoundStructure')
        if not isinstance(cs, dict):
            if eid in out and out[eid]['class'] == 'CompoundCeilingType':          # basic (single-layer 'Generic') ceiling: no structure, no thermal data in Revit either
                for nm_ in ('Thermal Resistance (R)', 'Thermal Mass', 'Heat Transfer Coefficient (U)'): _setp(out[eid]['params'], nm_, 'Double', 0.0)
            continue
        cs = cs.get('obj', cs); L = cs.get('m_layers') if isinstance(cs, dict) else None
        if not isinstance(L, list) or eid not in out: continue
        d = out[eid]['params']; R = 0.0; M_ = 0.0; tot = 0.0; ok = True
        for l in L:
            w = l.get('m_layerWidth')
            if not isinstance(w, float): ok = False; break
            tot += w
            if w <= 0: continue
            m = recs.get(_sid(l.get('m_materialId'))); mt = (m or {}).get('fields', {}).get('m_pMaterial') if m else None
            mt = mt.get('obj', mt) if isinstance(mt, dict) else None
            ps = None
            for s_ in ((mt or {}).get('m_assetMap') or {}).get('m_sharedAssetIdMap') or []:
                if (((s_.get('first') or {}).get('m_value') or {}).get('m_guid')) == _THERMAL_ASSET: ps = out.get(_sid(s_.get('second')), {}).get('params')
            k_ = ps.get('Thermal Conductivity') if ps else None; dn = ps.get('Density') if ps else None; sh = ps.get('Specific Heat') if ps else None
            if not all(isinstance(v, float) for v in (k_, dn, sh)) or k_ <= 0: continue            # layer material without thermal asset (e.g. 'Default'): contributes nothing; a type with none reports 0 / 0 / 0
            R += w / k_; M_ += w * dn * sh
        if not ok: continue
        _setp(d, 'Thermal Resistance (R)', 'Double', R); _setp(d, 'Thermal Mass', 'Double', M_)
        _setp(d, 'Heat Transfer Coefficient (U)', 'Double', 1.0 / R if R > 0 else 0.0)
        if out[eid]['class'] == 'BasicWallType': _setp(d, 'Width', 'Double', tot)

_MATTYPE = {3: 1, 4: 2, 5: 3, 1: 4, 7: 4, 8: 4, 2: 6}      # PropertySetElement Class of the material's structural asset slot (guid 2df6...) -> Material Type (measured 29/29 materials, 2023 Construction template)

def _material_type(out, recs):
    for eid, r in recs.items():
        if r['class'] != 'MaterialElem' or eid not in out: continue
        mt = r['fields'].get('m_pMaterial'); mt = mt.get('obj', mt) if isinstance(mt, dict) else None
        for s_ in ((mt or {}).get('m_assetMap') or {}).get('m_sharedAssetIdMap') or []:
            if (((s_.get('first') or {}).get('m_value') or {}).get('m_guid')) == '2df6c9ede4489e4aabb922c8664c012c':
                c_ = out.get(_sid(s_.get('second')), {}).get('params', {}).get('Class')
                if isinstance(c_, int) and c_ in _MATTYPE: _setp(out[eid]['params'], 'Material Type', 'Integer', _MATTYPE[c_])

def _analytical_column_rotation(out, recs):
    """2020-2022 analytical columns: Cross-Section Rotation = the angle of the owner column instance's x axis (atan2 of the transform, rst_advanced 2020 203 of 203; +-pi sign is not reproducible: the stored zero sign differs)"""
    import math
    for e_, o_ in out.items():
        if o_['class'] != 'AnalyticalModelColumn' or any(k.split('|')[0] == 'Cross-Section Rotation' for k in o_['params']): continue
        try:
            ow_ = int(recs[e_]['fields']['m_ownerElementId'])
            t_ = F.S_(recs[ow_]['fields'], 'm_pInstanceInfo', 'm_Trf')['m_3x3']
            _setp(o_['params'], 'Cross-Section Rotation', 'Double', math.atan2(t_[1][0], t_[0][0]))
        except Exception: continue

def _tag_angle(out, recs):
    """IndependentTag Angle from m_oTagOrientationCell: m_orientation 0 (horizontal) -> 0, 1 (vertical) -> pi/2, 2 (model / free) -> m_rotationAngle
    (Snowdon Structural 2024 vs Revit export: 794 tags, the stored angle alone was wrong for 38 = orientation 0 with 90/45/135 degrees stored, orientation 1 with 0 stored; with this rule 794/794)"""
    for e_, o_ in out.items():
        if o_['class'] != 'IndependentTag': continue
        try:
            cell_ = (F.S_(recs[e_]['fields'], 'm_oTagOrientationCell') or {}); cell_ = cell_.get('obj', cell_) if isinstance(cell_, dict) else {}
            a_ = cell_.get('m_rotationAngle'); ori_ = cell_.get('m_orientation')
            if os.environ.get('RVT_OLDTAGANGLE'):
                if not any(k.split('|')[0] == 'Angle' for k in o_['params']) and isinstance(a_, float): _setp(o_['params'], 'Angle', 'Double', a_)
                continue
            v_ = 0.0 if ori_ == 0 else (math.pi / 2 if ori_ == 1 else (a_ if ori_ == 2 and isinstance(a_, float) else None))
            if v_ is not None: _setp(o_['params'], 'Angle', 'Double', v_)
        except Exception: continue

def _ftin(ft):
    """feet (float) -> Revit imperial length string with 1/256 inch precision: 1'-9 129/256", 6", 4 181/256", -3'-2 95/256", 9'-10 1/2" """
    from fractions import Fraction
    n_ = round(abs(ft) * 12 * 256); sg_ = '-' if ft < 0 else ''
    ft_i, rem_ = divmod(n_, 12 * 256); inch_, fr_ = divmod(rem_, 256)
    fr_ = Fraction(fr_, 256); fs_ = ('%d/%d' % (fr_.numerator, fr_.denominator)) if fr_ else ''
    ins_ = ' '.join(x_ for x_ in (str(inch_) if inch_ or not fr_ else '', fs_) if x_)
    return sg_ + ((str(ft_i) + "'-" + ins_ + '"') if ft_i else ins_ + '"')

def _floor_elev_params(out, recs):
    """Floor: m_bottom / m_top (feet, absolute from the project base point) = Elevation at Bottom / Top (and Core, Thickness = Core Thickness = top - bottom, i.e. floors without finish layers)."""
    for e_, o_ in out.items():
        if o_['class'] != 'Floor': continue
        f_ = recs[e_]['fields']; b_ = f_.get('m_bottom'); t_ = f_.get('m_top'); pp = o_['params']
        if not (isinstance(b_, float) and isinstance(t_, float)) or abs(b_) > 1e6 or abs(t_) > 1e6: continue
        for nm_, v_ in (('Elevation at Bottom', b_), ('Elevation at Top', t_), ('Elevation at Bottom Core', b_), ('Elevation at Top Core', t_), ('Thickness', t_ - b_), ('Core Thickness', t_ - b_)):
            if not any(k_.split('|')[0] == nm_ and isinstance(x_, float) for k_, x_ in pp.items()): _setp(pp, nm_, 'Double', v_)

def _survey_elev_params(out, recs):
    """Elevation at Top / Bottom Survey = Elevation at Top / Bottom + the survey offset (minus the GeoLocation transform's z origin: 0 in the rst samples, 650 Residential, 780.5 Snowdon)"""
    off = None
    for e_, r_ in recs.items():
        if r_['class'] == 'GeoLocation':
            try: off = -float(r_['fields']['m_pInstanceInfo']['obj']['m_Trf']['m_or'][2])
            except Exception: off = None
            break
    if off is None: return
    for o_ in out.values():
        pp = o_['params']
        for nm in ('Top', 'Bottom'):
            v = next((x for k, x in pp.items() if k.split('|')[0] == 'Elevation at ' + nm and isinstance(x, float)), None)
            if v is not None and not any(k.split('|')[0] == 'Elevation at %s Survey' % nm for k in pp): _setp(pp, 'Elevation at %s Survey' % nm, 'Double', v + off)

_STEEL_DENSITY = 222.2602561112078          # 490 lbm/ft3 in Revit's internal mass units

def _steel_weight_params(out):
    """Revit 2026 steel columns / framing: Exact Weight = solid Volume x steel density, Weight = type Section Area x length x density, Paint Area = type Perimeter x length
    (Snowdon Structural 2026: 948 instances, exact to 1e-9; the length is the instance System Length)
    CAVEAT (measured 2026-11-01 vs Revit export, 907 members): Revit's Weight = section weight/length x CUT length (join-trimmed), not System Length; Weight/Cut Length is the constant 25.0043 per section. System Length equals Cut Length for 485 members (exact) and exceeds it for 422 (Weight too high by the trim, e.g. 410.49 vs 23.68*17.33). So Weight here is an UPPER BOUND, exact only for untrimmed members."""
    def g(o, nm):
        pp = o['params']
        for k in (nm + '|Double', nm):
            if isinstance(pp.get(k), (int, float)): return float(pp[k])
        for k, v in pp.items():
            if k.split('|')[0] == nm and isinstance(v, (int, float)): return float(v)
    for e_, o_ in out.items():
        if o_['class'] != 'FamilyInstance' or o_['params'].get('Category|ElementId') not in (-2001320, -2001330): continue
        t_ = out.get(o_['params'].get('Type Id|ElementId', o_['params'].get('Type Id')))
        if not t_: continue
        sa_, pe_, L_, V_ = g(t_, 'Section Area'), g(t_, 'Perimeter'), g(o_, 'System Length'), g(o_, 'Volume')
        if not any(k.split('|')[0] == 'Section Name Key' for k in t_['params']): continue
        if L_ is None and o_['params'].get('Category|ElementId') == -2001330:          # a column: System Length = the vertical extent of its solid (geometry run)
            zt_, zb_ = g(o_, 'Elevation at Top'), g(o_, 'Elevation at Bottom')
            if zt_ is not None and zb_ is not None and zt_ > zb_: L_ = zt_ - zb_; _setp(o_['params'], 'System Length', 'Double', L_)
        if V_ and V_ > 0: _setp(o_['params'], 'Exact Weight', 'Double', V_ * _STEEL_DENSITY)
        cl_ = g(o_, 'Cut Length') or L_
        if sa_ and cl_: _setp(o_['params'], 'Weight', 'Double', sa_ * cl_ * _STEEL_DENSITY)          # 465 of 465 with the cut length (the system length for columns)
        elif not sa_: _setp(o_['params'], 'Weight', 'Double', 0.0)          # joists / sections without a profile area: Weight and Paint Area 0 (483 of 483)
        if pe_ and L_: _setp(o_['params'], 'Paint Area', 'Double', pe_ * L_)
        elif not pe_: _setp(o_['params'], 'Paint Area', 'Double', 0.0)

_CUR_YR = [0]

def _view_sheet_params(out, recs):
    """views placed on sheets: Viewport Detail Number (m_detailNumber), Sheet Number / Sheet Name (sheet = the viewport's owner view), View Name, View Scale
    (round(1 / m_scale)); a placed view gets its viewport's values (m_sheetViewportElemIds), a view marker (Viewer/Section/elevation arrow, m_dbViewId) its view's"""
    def pv(x, nm):
        o = out.get(x); return o['params'].get(nm + '|String', o['params'].get(nm)) if o else None
    def scale(f):
        sc = f.get('m_scale'); return int(round(1.0 / sc)) if isinstance(sc, float) and sc > 0 else None
    sheets = {e for e, o in out.items() if o['class'].startswith('DBView') and isinstance(pv(e, 'Sheet Number'), str) and pv(e, 'Sheet Number') not in ('', '---')}   # sheets decode as DBViewDrafting
    info = {}; cnt_ = collections.Counter(); posinfo_ = {}
    for eid, o in out.items():
        if o['class'] == 'Viewport':
            v0_ = recs[eid]['fields'].get('m_dbViewId')
            if v0_ not in _INVALID: cnt_[int(v0_)] += 1
    multi_ = {v_ for v_, n_ in cnt_.items() if n_ > 1 and out.get(v_, {}).get('class') in ('DBViewLegend', 'DBViewSchedule')}          # legends / schedules placed on several sheets report no sheet ('---') for the view itself (rme_basic 2020: 609068, 890398, viewport 617765)
    for eid, o in out.items():
        if o['class'] != 'Viewport': continue
        f = recs[eid]['fields']; d = o['params']
        sh = f.get('m_ownerDBViewId'); sh = int(sh) if sh is not None else None; vw = f.get('m_dbViewId'); vw = int(vw) if vw is not None else None
        r = {}
        dn = f.get('m_detailNumber')
        if isinstance(dn, str): r['Detail Number'] = dn or '-'
        vpos_ = f.get('m_viewPosition')
        if isinstance(vpos_, dict) and isinstance(vpos_.get('m_xyz'), (list, tuple)) and len(vpos_['m_xyz']) >= 2 and vw not in _INVALID and vw is not None:
            posinfo_[vw] = (float(vpos_['m_xyz'][0]), float(vpos_['m_xyz'][1])); _setp(d, 'View Position X', 'Double', posinfo_[vw][0]); _setp(d, 'View Position Y', 'Double', posinfo_[vw][1])          # 2026+: the viewport's position on its sheet
        if sh not in _INVALID:
            for nm in ('Sheet Number', 'Sheet Name'):
                v = pv(sh, nm)
                if isinstance(v, str): r[nm] = v
        if vw not in _INVALID and vw in recs:
            vn = pv(vw, 'View Name') or pv(vw, 'Name')
            if isinstance(vn, str): r['View Name'] = vn
            sc = scale(recs[vw]['fields']) or scale(f)
            if sc: _setp(d, 'View Scale', 'Integer', sc); _setp(d, 'Scale Value    1:', 'Integer', sc)
            if vw not in multi_: info[vw] = r
        vw_m_ = vw in multi_
        for nm, v in r.items(): _setp(d, nm, 'String', '---' if (vw_m_ and (nm == 'Sheet Number' or (nm == 'Sheet Name' and not os.environ.get('RVT_OLDVIEWRULES')))) else v)
        for nm, pid in (('Sheet Number', -1005206), ('Sheet Name', -1005207), ('Detail Number', -1005201)):          # the viewport's own sheet properties (distinct built-in ids from the view-level Sheet Number -1006601)
            if nm in r: d['%s|String|%d' % (nm, pid)] = r[nm]
    for eid, o in out.items():
        f = recs[eid]['fields']; d = o['params']
        if 'm_sheetViewportElemIds' in f or o['class'].startswith('DBView'):
            sc = scale(f)
            if _CUR_YR[0] >= 2026 and o['class'] != 'Viewport' and not os.environ.get('RVT_OLDVIEWRULES'): _setp(d, 'View Position X', 'Double', posinfo_.get(eid, (0.0, 0.0))[0]); _setp(d, 'View Position Y', 'Double', posinfo_.get(eid, (0.0, 0.0))[1])
            if sc: _setp(d, 'View Scale', 'Integer', sc); _setp(d, 'Scale Value    1:', 'Integer', sc)
            for nm, v in info.get(eid, {}).items():
                if nm in ('Detail Number', 'Sheet Number', 'Sheet Name'): _setp(d, nm, 'String', v)
            if o['class'] == 'DBViewSchedule' and not os.environ.get('RVT_OLDVIEWRULES'): _setp(d, 'Sheet Number', 'String', '---'); _setp(d, 'Sheet Name', 'String', '---')          # a schedule view never reports its sheet (740 of 740 in the corpus, placed or not)
            if o['class'].startswith('DBView') and eid not in sheets and eid not in info:     # not placed on a sheet
                _setp(d, 'Sheet Number', 'String', '---'); _setp(d, 'Detail Number', 'String', '-')
                if not os.environ.get('RVT_OLDVIEWRULES') and not any(k_.split('|')[0] == 'Sheet Name' and isinstance(v_, str) and v_ != '---' for k_, v_ in d.items() if k_.startswith('Sheet Name|String')): _setp(d, 'Sheet Name', 'String', '---')
            elif o['class'].startswith('DBView') and eid not in sheets and not any(k_.split('|')[0] == 'Sheet Number' for k_ in d):     # a viewport whose sheet did not resolve: Revit still reports no sheet
                _setp(d, 'Sheet Number', 'String', '---')
        vw = f.get('m_dbViewId')
        if o['class'] in ('Viewer', 'Viewer3d', 'Section', 'InteriorElevArrow', 'InteriorElev', 'Callout', 'Elevation') and vw is not None and int(vw) in recs:
            vw = int(vw); r = info.get(vw)
            if _CUR_YR[0] >= 2026 and not os.environ.get('RVT_OLDVIEWRULES'): _setp(d, 'View Position X', 'Double', posinfo_.get(vw, (0.0, 0.0))[0]); _setp(d, 'View Position Y', 'Double', posinfo_.get(vw, (0.0, 0.0))[1])
            if vw in sheets: r = {'Sheet Number': pv(vw, 'Sheet Number'), 'Detail Number': '-'}       # the marker of a sheet itself
            if out.get(vw, {}).get('class') == 'DBViewSchedule' and not os.environ.get('RVT_OLDVIEWRULES'): r = None          # the marker of a schedule never reports its sheet (rme_basic 2020 / 2022 / Snowdon 2024: 25 of 25 '---', placed once or not)
            _setp(d, 'Sheet Number', 'String', (r or {}).get('Sheet Number', '---'))
            dn_ = (r or {}).get('Detail Number', '-')
            if dn_ in ('-', '') and not os.environ.get('RVT_OLDVIEWRULES'):          # the viewport's number is blank: the marker shows the number stored on its view (Snowdon Plumbing 2024: 237291 -> '3')
                v2_ = pv(vw, 'Detail Number')
                if isinstance(v2_, str) and v2_ not in ('', '-'): dn_ = v2_
            _setp(d, 'Detail Number', 'String', dn_)
            if isinstance(pv(vw, 'Associated Level'), str): _setp(d, 'Associated Level', 'String', pv(vw, 'Associated Level'))          # a marker shows its target view's level (rme_basic 2020: 52 of 52 missing)
            sn_ = (r or {}).get('Sheet Name')
            if sn_ is None:
                sn_ = None if os.environ.get('RVT_OLDVIEWRULES') else pv(vw, 'Sheet Name')                       # a view whose viewport owner is unresolved still carries its sheet name (Snowdon Structural 2024: 27 of 27 markers)
                if not isinstance(sn_, str): sn_ = '---'
            _setp(d, 'Sheet Name', 'String', sn_)          # unplaced view: '---' (Snowdon Electrical 2025 3650); placed: the sheet's name
            sc = scale(recs[vw]['fields'])
            if sc: _setp(d, 'View Scale', 'Integer', sc); _setp(d, 'Scale Value    1:', 'Integer', sc)
            # referencing view / sheet: a marker drawn in a view that is placed on a sheet references its target view from that sheet and detail number
            hv = f.get('m_ownerDBViewId'); hv = int(hv) if hv is not None and hv not in _INVALID else None
            if hv in info and hv != vw:
                for tgt in (d, out[vw]['params'] if vw in out else None):
                    if tgt is None: continue
                    if isinstance(info[hv].get('Sheet Number'), str): _setp(tgt, 'Referencing Sheet', 'String', info[hv]['Sheet Number'])
                    if isinstance(info[hv].get('Detail Number'), str): _setp(tgt, 'Referencing Detail', 'String', info[hv]['Detail Number'])
_COVER_NAMES = {-1013439: 'Rebar Cover - Bottom Face', -1013438: 'Rebar Cover - Top Face', -1013437: 'Rebar Cover - Other Faces', -1013436: 'Rebar Cover - Interior Face', -1013435: 'Rebar Cover - Exterior Face'}

def _rebar_cover_params(out, recs):
    """Rebar Cover - <face> (ElementId of a CoverType): stored per element in m_cellList cells' m_stableFaceRefsMap as (face ref -> {m_paramId (unsigned 64 of the negative parameter id), m_setting = cover type id}).
    Several entries of one parameter that disagree = -1 (wall 600777 in 2024 Structural); a sibling parameter of the same set (Bottom/Top/Other or Interior/Exterior/Other) with no entry = -1 (606358 Top)."""
    for e_, o_ in out.items():
        cl_ = recs[e_]['fields'].get('m_cellList')
        cells_ = ((cl_ or {}).get('obj') or {}).get('m_cells') if isinstance(cl_, dict) else None
        if not isinstance(cells_, list): continue
        vals_ = {}
        for c_ in cells_:
            m_ = ((c_ or {}).get('obj') or {}).get('m_stableFaceRefsMap') if isinstance(c_, dict) else None
            if not isinstance(m_, list): continue
            for it_ in m_:
                sec_ = it_.get('second') if isinstance(it_, dict) else None
                if not isinstance(sec_, dict): continue
                try: pid_ = int(sec_['m_paramId']); st_ = int(sec_['m_setting'])
                except Exception: continue
                if pid_ >= 1 << 63: pid_ -= 1 << 64
                if pid_ in _COVER_NAMES and 0 < st_ < 1 << 40: vals_.setdefault(pid_, set()).add(st_)
        if not vals_: continue
        wall_ = -1013436 in vals_ or -1013435 in vals_
        for pid_ in ((-1013437, -1013436, -1013435) if wall_ else (-1013439, -1013438, -1013437)):
            v_ = vals_.get(pid_, set()); _setp(o_['params'], _COVER_NAMES[pid_], 'ElementId', next(iter(v_)) if len(v_) == 1 else -1)

def _view_dependency(out, recs):
    """Dependency (-1005182, String) of views and their viewers / viewports / section marks: 'Primary' when the view has dependent views, 'Dependent on <primary name>' when m_primaryViewId is set, else 'Independent'
    (Revit exports, 66 corpus files: only the rme samples have Primary / Dependent)."""
    def nm(x):
        o = out.get(x)
        if not o: return None
        for k in ('View Name|String', 'View Name', 'Name|String', 'Name'):
            if isinstance(o['params'].get(k), str): return o['params'][k]
    def view_of(e_, o_):
        if o_['class'].startswith(('DBView', 'RbsDbView')): return e_
        v_ = recs[e_]['fields'].get('m_dbViewId')
        try: return int(v_)
        except Exception: return None
    dep = {}
    for e_, o_ in out.items():
        if not o_['class'].startswith(('DBView', 'RbsDbView')): continue
        f_ = recs[e_]['fields']; pr_ = f_.get('m_primaryViewId'); ds_ = f_.get('m_dependentViewIds')
        try: pr_ = int(pr_)
        except Exception: pr_ = None
        if pr_ is not None and pr_ not in _INVALID and pr_ in out:
            n_ = nm(pr_); dep[e_] = ('Dependent on ' + n_) if n_ else None
        elif isinstance(ds_, list) and ds_: dep[e_] = 'Primary'
        else: dep[e_] = 'Independent'
    for e_, o_ in out.items():
        if o_['class'] not in _DEP_CLASSES and not o_['class'].startswith(('DBView', 'RbsDbView')): continue
        v_ = view_of(e_, o_); d_ = dep.get(v_, 'Independent' if v_ is None or v_ in _INVALID else None)
        if d_ is not None and not any(k_.split('|')[0] == 'Dependency' for k_ in o_['params']): _setp(o_['params'], 'Dependency', 'String', d_)
        if out.get(v_, {}).get('class') == 'DBViewAnonDrafting' and not os.environ.get('RVT_NOVSTYLE') and not any(k_.split('|')[0] == 'Visual Style' for k_ in o_['params']): _setp(o_['params'], 'Visual Style', 'Integer', 2)          # drafting views, their viewers and viewports: 322/322 = 2 in the Revit exports (gt4, 66 files)

_DEP_CLASSES = ('Viewer', 'Viewer3d', 'Viewport', 'Section', 'InteriorElevArrow', 'Callout', 'Elevation', 'GCSViewport')

_SCALE_STR = {1: ' 12" = 1\'-0" ', 4: ' 3" = 1\'-0" ', 8: ' 1 1/2" = 1\'-0" ', 12: ' 1" = 1\'-0" ', 16: ' 3/4" = 1\'-0" ', 24: ' 1/2" = 1\'-0" ', 48: ' 1/4" = 1\'-0" ', 96: ' 1/8" = 1\'-0" ', 240: ' 1" = 20\'-0" ', 384: ' 1/32" = 1\'-0" ', 64: ' ', 120: ' ', 128: ' '}          # Revit exports (gt4, 8 scales x 400 viewports); 64/120/128 export a blank

def _viewport_view_params(out, recs):
    """A viewport exposes the parameters of the view it places (View Scale, Crop View, Far Clip ..., Dependency): copy the view's parameter entries the viewport lacks (exact key)."""
    for e_, o_ in out.items():
        if o_['class'] != 'Viewport': continue
        try: v_ = int(recs[e_]['fields'].get('m_dbViewId'))
        except Exception: continue
        vo_ = out.get(v_)
        if not vo_ or not vo_['class'].startswith('DBView'): continue
        sc_ = next((x_ for k_, x_ in o_['params'].items() if k_.split('|')[0] == 'View Scale' and isinstance(x_, int) and k_.split('|')[1:2] == ['Integer']), None)
        if sc_ in _SCALE_STR and not os.environ.get('RVT_NOVPSCALE') and not any(k_.split('|')[0] == 'View Scale' and k_.split('|')[1:2] == ['String'] for k_ in o_['params']): _setp(o_['params'], 'View Scale', 'String', _SCALE_STR[sc_])
        for k_, x_ in vo_['params'].items():
            if k_ not in o_['params'] and 'Orientation' not in k_: o_['params'][k_] = x_          # Orientation differs per viewport vs view in 2024 Structural (8 wrong): not copied

def _view_referencing_params(out, recs):
    """Referencing Sheet / Referencing Detail of a referenced view (callout / section / elevation / plan reference): the ViewReferencing record stores view -> (m_refViewId, m_refSheetId); the sheet is the sheet number of m_refSheetId, the detail the detail number of the viewport of m_refViewId on that sheet. Markers and viewports of the view carry the same values; every other view reports ''"""
    pairs = {}
    for e_, r_ in recs.items():
        if r_['class'] != 'ViewReferencing': continue
        for pr in r_['fields'].get('m_referencingPair') or []:
            sd = pr.get('second') or {}
            try: pairs[int(pr['first'])] = (int(sd['m_refViewId']), int(sd['m_refSheetId']))
            except Exception: pass
    def pv(x, nm):
        o = out.get(x); return o['params'].get(nm + '|String', o['params'].get(nm)) if o else None
    vp = {}
    for e_, o_ in out.items():
        if o_['class'] != 'Viewport': continue
        f_ = recs[e_]['fields']
        try: vp[(int(f_['m_ownerDBViewId']), int(f_['m_dbViewId']))] = f_.get('m_detailNumber')
        except Exception: pass
    res = {}
    for v_, (rv_, rs_) in pairs.items():
        sn = pv(rs_, 'Sheet Number')
        if not isinstance(sn, str) or sn in ('', '---'): continue
        dn = vp.get((rs_, rv_)); res[v_] = (sn, dn if isinstance(dn, str) and dn else '-')
    for e_, o_ in out.items():
        c_ = o_['class']; f_ = recs[e_]['fields']
        if not (c_.startswith('DBView') or c_ in ('Viewer', 'Viewport', 'InteriorElevArrow', 'Section', 'Callout', 'Elevation')): continue
        vw = e_ if c_.startswith('DBView') else f_.get('m_dbViewId')
        try: vw = int(vw)
        except Exception: continue
        sn, dn = res.get(vw, ('', ''))
        _setp(o_['params'], 'Referencing Sheet', 'String', sn); _setp(o_['params'], 'Referencing Detail', 'String', dn)
        if c_ == 'InteriorElevArrow' and (sn or dn):
            par = f_.get('m_parentId')
            try: par = int(par)
            except Exception: par = None
            if par in out and not out[par]['params'].get('Referencing Sheet|String', out[par]['params'].get('Referencing Sheet')):
                _setp(out[par]['params'], 'Referencing Sheet', 'String', sn); _setp(out[par]['params'], 'Referencing Detail', 'String', dn)
    for e_, o_ in out.items():
        if o_['class'] == 'InteriorElev' and 'Referencing Sheet' not in o_['params'] and 'Referencing Sheet|String' not in o_['params']:
            _setp(o_['params'], 'Referencing Sheet', 'String', ''); _setp(o_['params'], 'Referencing Detail', 'String', '')

def _wsize_key(sz):
    """sort key of a conductor size string, larger conductor = larger key: AWG '#14'..'#1' < '1/0'..'4/0' < kcmil / metric numbers"""
    t = sz.strip().lstrip('#')
    try:
        if sz.strip().startswith('#'): return -float(t)
        if t.endswith('/0'): return float(t[:-2])
        return 10 + float(re.match(r'[0-9.]+', t).group(0))
    except Exception: return 0.0

def _circuit_params(out, recs):
    """electrical circuits (RbsElectricalSystem): Number of Elements = load connectors, Panel = the panel's Panel Name (connector of type 4 to the panel),
    Voltage = the panel distribution system's line-to-ground (1 pole) or line-to-line (2/3 poles) voltage type's Actual Voltage, currents = load / voltage"""
    for e_, o_ in out.items():
        if o_['class'] != 'RbsElectricalSystem': continue
        f = recs[e_]['fields']; p_ = o_['params']
        cm = F.S_(f, 'm_pConnectorMgr', 'm_connPtrArray') or []
        loads, panel = set(), None
        for cn in cm:
            cn = cn.get('obj', cn) if isinstance(cn, dict) else {}
            for rf in cn.get('m_arrRefs') or []:
                t_ = int(rf.get('m_id')) if rf.get('m_id') is not None else None
                if t_ is None or t_ == e_: continue
                if rf.get('m_connType') == 4: panel = t_
                elif rf.get('m_connType') == 1: loads.add(t_)
        if not cm: continue
        _setp(p_, 'Number of Elements', 'Integer', len(loads))
        pp = out.get(panel, {}).get('params', {}) if panel is not None else {}
        pn = pp.get('Panel Name')
        if panel is None:
            p_['Panel'] = ''
            if not p_.get('Circuit Number'): p_['Circuit Number'] = '<unnamed>'          # circuit not connected to a panel
            vc_ = collections.Counter(round(v_, 6) for t_ in loads for k_, v_ in out.get(t_, {}).get('params', {}).items() if k_.split('|')[0].endswith('Voltage') and isinstance(v_, float) and v_ > 0)
            if vc_ and not os.environ.get('RVT_NOLOADVOLT') and not isinstance(p_.get('Voltage'), float): p_['Voltage'] = vc_.most_common(1)[0][0]          # panel-less circuit: the voltage the loads' own '... Voltage' parameters share (rme_basic 2020: 37 of 37)
        elif isinstance(pn, str): p_['Panel'] = pn
        ds = pp.get('Distribution System|ElementId') or pp.get('Distribution System')
        np_ = p_.get('Number of Poles')
        if not isinstance(ds, int) or ds not in out or not isinstance(np_, int): continue
        dp = out[ds]['params']
        vt = dp.get('Line to Ground Voltage') if np_ == 1 else dp.get('Line to Line Voltage')
        v_ = out.get(vt, {}).get('params', {}).get('Actual Voltage') if isinstance(vt, int) else None
        if not isinstance(v_, float) or v_ <= 0: continue
        p_['Voltage'] = v_
        k_ = math.sqrt(3) if np_ == 3 else 1.0
        al, tl = p_.get('Apparent Load'), p_.get('True Load')
        if isinstance(al, float): p_['Apparent Current'] = al / (v_ * k_)
        if isinstance(tl, float): p_['True Current'] = tl / (v_ * k_)
        if isinstance(al, float) and isinstance(tl, float) and al > 0: p_['Power Factor'] = tl / al
        vlg = out.get(dp.get('Line to Ground Voltage'), {}).get('params', {}).get('Actual Voltage') if isinstance(dp.get('Line to Ground Voltage'), int) else None
        vg = v_ / 2.0 if np_ == 2 else (vlg if np_ == 3 and isinstance(vlg, float) and vlg > 0 else v_ / (math.sqrt(3) if np_ == 3 else 1.0))      # per-pole voltage: phase load / it = phase current (1 pole: L-G; 2 poles: L-L / 2; 3 poles: the L-G voltage type)
        pl = [p_.get('Apparent Load Phase ' + ph) for ph in 'ABC']; pl = [a for a in pl if isinstance(a, float) and a > 0]
        _setp(p_, 'Balanced Load', 'Integer', 1 if np_ > 1 and len(pl) == np_ and max(pl) - min(pl) <= 1e-6 * max(pl) else 0)      # multi-pole circuit with equal phase loads
        nph = 3 if dp.get('Phase') == 1 else 2                                # distribution system Phase 1 = three-phase (A B C), 0 = single-phase (A B)
        cn_ = p_.get('Circuit Number')
        if isinstance(cn_, str) and cn_ and all(t.strip().isdigit() for t in cn_.split(',')):
            sl = [int(t) for t in cn_.split(',')]
            if len(sl) == 1 and np_ > 1: sl = [sl[0] + 2 * k for k in range(np_)]          # a multi-pole circuit numbered by its first slot occupies every second slot below it
            pl_ = ''.join('ABC'[((t - 1) // 2) % nph] for t in sl)      # panel slots: rows of two, phases cycle per row
            p_['Phase Label'] = ''.join(sorted(pl_)) if len(pl_) == 3 else pl_          # three-pole: always 'ABC'
        if True:
            for ph in 'ABC':
                for lk, ck in (('Apparent Load Phase ', 'Apparent Current Phase '), ('True Load Phase ', 'True Current Phase ')):
                    if isinstance(p_.get(lk + ph), float): p_[ck + ph] = p_[lk + ph] / vg

def _fi_circuit_params(out, recs):
    """family instances with electrical connectors: Circuit Number = numbers of the circuits (RbsElectricalSystem, connector type 4) they sit on, Panel = the first circuit's panel"""
    for e_, o_ in out.items():
        if o_['class'] != 'FamilyInstance': continue
        cm = F.S_(recs[e_]['fields'], 'm_pConnectorManager', 'm_connPtrArray')
        if not isinstance(cm, list): continue
        cs = []
        for cn in cm:
            for rf in (cn.get('obj', cn) if isinstance(cn, dict) else {}).get('m_arrRefs') or []:
                t_ = rf.get('m_id')
                if rf.get('m_connType') == 4 and t_ is not None and int(t_) in out and out[int(t_)]['class'] == 'RbsElectricalSystem' and int(t_) not in cs: cs.append(int(t_))
        if not cs: continue
        cp = [out[c_]['params'] for c_ in cs]; nums = [q.get('Circuit Number') for q in cp]
        if not all(isinstance(v, str) for v in nums): continue
        p_ = o_['params']
        p_['Circuit Number'] = ','.join(sorted(set(nums), key=lambda v: (0, int(v)) if v.isdigit() else (1, v)))
        if isinstance(cp[0].get('Panel'), str): p_['Panel'] = cp[0]['Panel']

_SYSCLASS = {1: 'Supply Air', 2: 'Return Air', 3: 'Exhaust Air', 7: 'Hydronic Supply', 8: 'Hydronic Return', 16: 'Sanitary', 19: 'Domestic Hot Water', 20: 'Domestic Cold Water', 22: 'Other', 23: 'Fire Protection Wet', 17: 'Vent', 24: 'Fire Protection Dry', 25: 'Fire Protection Pre-Action', 26: 'Fire Protection Other'}      # connector m_eSystemType (measured 2020 rme_basic)

def _fi_system_params(out, recs):
    """family instances on duct / pipe systems: System Name = names of the connected systems (connector type 4 refs, in connector order, distinct);
    System Classification when every system connector has the same type (multi-system fittings list a classification per connector: not reproduced)"""
    for e_, o_ in out.items():
        if o_['class'] != 'FamilyInstance': continue
        cm = F.S_(recs[e_]['fields'], 'm_pConnectorManager', 'm_connPtrArray')
        if not isinstance(cm, list): continue
        names, types, stypes = [], set(), []; seq_ = []
        for cn in cm:
            o = cn.get('obj', cn) if isinstance(cn, dict) else {}
            ts_ = next((m.get('obj', m).get('m_eSystemType') for m in (o.get('m_modifiers') or []) if isinstance(m, dict) and m.get('obj', m).get('m_eSystemType') is not None), None)
            seq_.append(_SYSCLASS.get(ts_, 'Power') if ts_ is not None else 'Power')
            for m in o.get('m_modifiers') or []:
                m = m.get('obj', m) if isinstance(m, dict) else {}
                t_ = m.get('m_idSystem')
                if t_ is not None and int(t_) in out and out[int(t_)]['class'] in ('RbsHvacSystem', 'RbsPipingSystem'):
                    nm = out[int(t_)]['params'].get('System Name') or out[int(t_)]['params'].get('Name')
                    if isinstance(nm, str) and nm and nm not in names: names.append(nm)
                    st_ = recs[int(t_)]['fields'].get('m_typeId')
                    if st_ is not None and int(st_) not in stypes: stypes.append(int(st_))
                if m.get('m_eSystemType') in _SYSCLASS and m.get('m_idSystem') is not None and int(m['m_idSystem']) in out and out[int(m['m_idSystem'])]['class'] in ('RbsHvacSystem', 'RbsPipingSystem'): types.add(m['m_eSystemType'])
        if len(stypes) >= 1 and not os.environ.get('RVT_OLDVIEWRULES'): _setp(o_['params'], 'System Type', 'ElementId', stypes[0] if len(stypes) == 1 else -1)          # the system's type (piping / duct system type element), Revit's System Type of a fitting, -1 when it joins several system types; needs the complete MEP records (RVT_NOFAST=1 until the Rust path decodes past the geometry block)
        if names: _setp(o_['params'], 'System Name', 'String', ','.join(names))
        if len(types) == 1 and len(names) == 1: _setp(o_['params'], 'System Classification', 'String', _SYSCLASS[next(iter(types))])
        if seq_ and not os.environ.get('RVT_NOCONNCLASS'):          # a classification per connector in connector order, consecutive repeats collapsed, 'Power' for an electrical connector (rme_basic 2020: 1843 of 1843)
            seq_ = [a_ for i_, a_ in enumerate(seq_) if i_ == 0 or a_ != seq_[i_ - 1]]
            _setp(o_['params'], 'System Classification', 'String', ','.join(seq_))

def _hub_params(out, recs, yr=None):
    """analytical nodes (Hub) and their reference points: Connection Status 2 when two or more analytical members meet at the node, else 0"""
    for e_, o_ in out.items():
        if o_['class'] != 'Hub': continue
        f = recs[e_]['fields']
        cm = F.S_(f, 'm_oConnectorManager', 'm_connPtrArray')
        if not isinstance(cm, list): continue
        n = sum(len((cn.get('obj', cn) if isinstance(cn, dict) else {}).get('m_arrRefs') or []) for cn in cm)
        k1 = {recs[int(a['m_id'])]['class'] for cn in cm for a in (cn.get('obj', cn) if isinstance(cn, dict) else {}).get('m_arrRefs') or [] if int(a['m_id']) in recs}
        st = 1 if n >= 2 or (k1 & {'AnalyticalModelBeam', 'AnalyticalModelSlab', 'AnalyticalMember'}) else 0      # one member alone: beams / slabs report connected, columns mostly not (rst_basic: 21 of 28 columns connected: remainder open; 2023 analytical members: 197 of 264 single-member hubs connected)
        if st and not (yr and yr.isdigit() and int(yr) >= 2023): st = 2             # the enum value of 'connected' is 2 in Revit 2020-2022 (gt: 2/0) and 1 in 2023 (gt: 1/0)
        _setp(o_['params'], 'Connection Status', 'Integer', st)
        for c_ in F.S_(f, 'm_cellList', 'm_cells') or []:
            pt = F.S_(c_, 'm_pointId') if isinstance(c_, dict) else None
            if pt is not None and int(pt) in out: _setp(out[int(pt)]['params'], 'Connection Status', 'Integer', st)
            if pt is not None and int(pt) in out and yr and yr.isdigit() and int(yr) >= 2023 and not os.environ.get('RVT_OLDVIEWRULES'): _setp(out[int(pt)]['params'], 'Moves With Grids', 'Integer', 0 if st else 1)          # 2023 analytical reference points: free (1) exactly when the node is unconnected (rst_advanced 2023: 480 of 499; Arch_Link / rme_basic all)
        if yr and yr.isdigit() and int(yr) >= 2023 and not os.environ.get('RVT_OLDVIEWRULES'): _setp(o_['params'], 'Moves With Grids', 'Integer', 0)          # the hub itself never moves with grids (1,700 of 1,700 in 2023)

def _wire_params(out, recs):
    """electrical wires: Revit's Hot/Neutral/Ground Conductors and Wire Size follow from the circuits the wire carries (m_pDesignPropManager.m_setidCircuits):
    hot = sum of the circuits' hot conductors, grouped by size (largest first); neutral / ground = the largest count and size among the circuits; plus the wire's stored adjustments"""
    for e_, o_ in out.items():
        if o_['class'] != 'RbsWireCurve': continue
        dp = F.S_(recs[e_]['fields'], 'm_pDesignPropManager') or {}
        cs = [int(c_) for c_ in (dp.get('m_setidCircuits') or []) if int(c_) in out]
        p_ = o_['params']
        et = recs[e_]['fields'].get('m_eType')
        if isinstance(et, int): p_['Type|Integer|-1140097'] = et                 # wiring type (arc / chamfer); 'Type' alone is the ElementId type
        if cs:
            cp = [out[c_]['params'] for c_ in cs]
            pn = [q.get('Panel') for q in cp]
            if isinstance(pn[0], str): p_['Panel'] = pn[0]                       # Revit shows the first circuit's panel (circuit numbers of all circuits)
            nums = [q.get('Circuit Number') for q in cp]
            if nums and all(isinstance(v, str) for v in nums):
                u = sorted(set(nums), key=lambda v: (0, int(v)) if v.isdigit() else (1, v))
                p_['Circuits'] = ','.join(u)                                     # distinct circuit numbers, numeric order
            if all(isinstance(q.get('Load Name'), str) for q in cp): p_['Circuit Load Name'] = ','.join(q['Load Name'] for q in cp)      # circuit order (m_setidCircuits)
            ds = []
            for q in cp:
                v_, np_, r_ = q.get('Voltage'), q.get('Number of Poles'), q.get('Rating')
                if not all(isinstance(a, (int, float)) and not isinstance(a, bool) for a in (v_, np_, r_)): ds = None; break
                ds.append('%gV-%dP/%gA' % (round(v_ / 10.763910416709722, 6), int(np_), round(r_, 6)))      # voltage stored in kg ft2 / (s3 A): 1 V = 10.7639 internal
            if ds: p_['Circuit Description'] = ','.join(ds)
        parts = []
        for c_ in cs:
            ws = out[c_]['params'].get('Wire Size')
            if not isinstance(ws, str) or not ws: parts = None; break
            q = [re.match(r'\s*(\d+)-(.+)', t) for t in ws.split(',')]
            if len(q) != 3 or not all(q): parts = None; break
            parts.append([(int(m.group(1)), m.group(2).strip()) for m in q])
        if not parts: continue
        hot = collections.Counter()
        for pp in parts: hot[pp[0][1]] += pp[0][0]
        nh = sum(hot.values()) + _sid(dp.get('m_nHotAdjustment') or 0)
        neu = max((pp[1] for pp in parts), key=lambda a: (_wsize_key(a[1]), a[0])); gnd = max((pp[2] for pp in parts), key=lambda a: (_wsize_key(a[1]), a[0]))
        nn = max(pp[1][0] for pp in parts) + _sid(dp.get('m_nNeutralAdjustment') or 0); ng = max(pp[2][0] for pp in parts) + _sid(dp.get('m_nGroundAdjustment') or 0)
        p_['Hot Conductors'] = nh; p_['Neutral Conductors'] = nn; p_['Ground Conductors'] = ng
        p_['Wire Size'] = ', '.join(['%d-%s' % (n_, z_) for z_, n_ in sorted(hot.items())] + ['%d-%s' % (nn, neu[1]), '%d-%s' % (ng, gnd[1])])

_HOSTID_SELF = {'SWall', 'ArcWall', 'JoistSystem', 'ProfileRoof', 'FootPrintRoof', 'ExtrusionRoof', 'TrussElement', 'Ceiling'}     # Revit's Host Id = the host for these host classes, -1 otherwise (train split counts)
def _host_params(out, recs):
    """FamilyInstance 'Host' (String) and 'Host Id' (ElementId), derived from m_hostId:
    no host -> 'Level : <level name>'; SketchPlane host -> the element whose face the plane references ('<not associated>' for a free plane);
    other hosts -> '<Family Name> : <Type Name>' of the host's type. Host Id = the host for wall/roof/ceiling/joist/truss hosts, else -1."""
    def nm(x): return (out.get(x) or {}).get('params', {}).get('Name') or (recs.get(x) or {}).get('fields', {}).get('m_name')
    def famtype(x):
        o = out.get(x)
        if not o: return None
        t = o['params'].get('Type Id'); tp = (out.get(int(t)) or {}).get('params', {}) if isinstance(t, int) else {}
        fn, tn = tp.get('Family Name'), tp.get('Type Name')
        return '%s : %s' % (fn, tn) if fn and tn else None
    def lvname(f):
        lv = f.get('m_assocLevelId'); return nm(int(lv)) if lv is not None and int(lv) not in _INVALID else None
    def refname(ref):
        rc = out[ref]['class'] if ref in out else None
        if rc == 'Level': return 'Level : ' + (nm(ref) or '')
        if rc in ('Grid', 'GridLine'): return 'Grid : ' + (nm(ref) or '')
        if rc == 'ReferencePlane': return 'Reference Plane : ' + (nm(ref) or '')
        return famtype(ref)
    # Work Plane (String): the sketch plane's datum (level / grid / reference plane) or referenced face's element, else the host's work plane
    # (beams of a beam system), else the element's level, else '<not associated>'
    def spname(sp):
        if sp not in out or out[sp]['class'] != 'SketchPlane': return None
        pr = F.S_(recs[sp]['fields'], 'm_oPlaneRef') or {}
        for k in ('m_datumPlaneId',):
            v = pr.get(k)
            if v is not None and int(v) not in _INVALID and int(v) in out: return refname(int(v))
        ref = F.S_(pr, 'm_geomRef', 'm_elemId'); ref = int(ref) if ref is not None else None
        if ref not in _INVALID and ref in out: return refname(ref)
        return '<not associated>'
    def wplane(eid, depth=0):
        o = out[eid]; w = o['params'].get('Work Plane|String')
        if w: return w
        f = recs[eid]['fields']; sp = f.get('m_assocSketchPlaneId', f.get('m_sketchPlaneId')); sp = int(sp) if sp is not None else None
        if sp in _INVALID and f.get('m_sketchId') is not None and int(f['m_sketchId']) in recs:
            sp = recs[int(f['m_sketchId'])]['fields'].get('m_sketchPlaneId'); sp = int(sp) if sp is not None else None
        w = spname(sp) if sp not in _INVALID else None
        if w is None and depth < 2:
            h = f.get('m_hostId'); h = int(h) if h is not None else None
            if h not in _INVALID and h in out and out[h]['class'] in ('FamilyInstance', 'JoistSystem', 'CurveElem'): w = wplane(h, depth + 1)
        if w is None:
            ln = lvname(f); w = ('Level : ' + ln) if ln else '<not associated>'
        o['params']['Work Plane|String'] = w
        return w
    for eid, o in out.items():
        if o['class'] in ('FamilyInstance', 'JoistSystem', 'CurveElem'): wplane(eid)
    for eid, o in out.items():
        if o['class'] != 'FamilyInstance': continue
        f = recs[eid]['fields']; h = F.S_(f, 'm_hostId'); h = int(h) if h is not None else None
        d = o['params']; hc = out[h]['class'] if h in out else None
        if h in _INVALID or hc is None:
            lv = f.get('m_assocLevelId'); ln = nm(int(lv)) if lv is not None and int(lv) not in _INVALID else None
            d['Host Id|ElementId'] = -1
            d['Host|String'] = ('Level : ' + ln) if ln else (None if os.environ.get('RVT_HOSTNONE_OFF') else 'None')      # no host and no associated level: Revit prints 'None' (392 Snowdon Electrical, 43 Site, 77 rst_advanced values)
            if d['Host|String'] is None: del d['Host|String']
            continue
        d['Host Id|ElementId'] = h if hc in _HOSTID_SELF else -1
        if hc == 'SketchPlane':
            ref = F.S_(recs[h]['fields'], 'm_oPlaneRef', 'm_geomRef', 'm_elemId'); ref = int(ref) if ref is not None else None
            if ref in _INVALID: d['Host|String'] = '<not associated>'
            else:
                v = famtype(ref)
                if v: d['Host|String'] = v
        elif hc == 'Level':
            ln = nm(h)
            if ln: d['Host|String'] = 'Level : ' + ln
        elif hc == 'SiteSurface':                                       # a subregion is a SiteSurface hosted by the toposurface
            sh = recs[h]['fields'].get('m_hostId'); d['Host|String'] = 'Subregion' if sh is not None and int(sh) not in _INVALID else 'Surface'
        elif hc == 'Toposolid': d['Host|String'] = 'Sub-Division'          # instances on a toposolid (2024-2026 Snowdon Site: 43 per file)
        elif hc == 'BoundaryConditions': d['Host|String'] = 'Boundary Conditions'
        elif hc == 'BuildingPad':
            t = out[h]['params'].get('Type Id', recs[h]['fields'].get('m_buildingPadTypeId'))
            tn = ((out.get(int(t)) or {}).get('params', {}).get('Type Name') or nm(int(t))) if t is not None and int(t) not in _INVALID else None
            if tn: d['Host|String'] = 'Pad : ' + tn
        else:
            v = famtype(h)
            if v: d['Host|String'] = v

def _rebar_number(out, recs):
    """Rebar Number (String) = the number stored in the rebar's cell list (m_cellList.m_cells[*].m_schemaId2SubelemIdNumbers[0].second[0].second); 40 of 40 sampled rebars of rst_basic 2020 carry exactly the oracle value."""
    def find(o, depth=0):
        if depth > 4: return None
        if isinstance(o, dict):
            if 'm_schemaId2SubelemIdNumbers' in o:
                try:
                    v = o['m_schemaId2SubelemIdNumbers'][0]['second'][0]['second']
                    return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None
                except Exception: return None
            for k, v in o.items():
                if k.startswith('m_pParam'): continue
                r = find(v, depth + 1)
                if r is not None: return r
        elif isinstance(o, list):
            for v in o[:6]:
                r = find(v, depth + 1)
                if r is not None: return r
        return None
    for eid, o in out.items():
        if o['class'] not in ('Rebar', 'RebarInSystem'): continue
        v = find(recs[eid]['fields'].get('m_cellList'))
        if v is not None and v > 0: o['params']['Rebar Number|String'] = str(v)

if __name__ == '__main__':
    p = params(sys.argv[1])
    if '--json' in sys.argv: json.dump({str(k): v for k, v in p.items()}, open(sys.argv[sys.argv.index('--json') + 1], 'w'), default=str)
    print(len(p), 'elements;', sum(len(v['params']) for v in p.values()), 'parameter values')
