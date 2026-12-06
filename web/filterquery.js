// Canonical picker query DSL (~/.config/docs/query-dsl.md), JS port of revit-ballet core/Query (QueryParser, QuerySchema, QueryEngine, FieldCompare, NaturalComparer, TextMatch).
// Rows are plain objects; a missing/null/"" cell is "no value". Usage: run(rows, schema, "single /s count") -> {rows, rowIndices, columns, ordersRows, filterFields}.
// The parser never fails: anything half typed is inert.
export const Verb = {FilterValue: 'fv', FilterType: 'ft', AddType: 'at', RemoveType: 'rt', Sort: 's', Reverse: 'rv'};
export const TermForm = {Text: 'Text', Scoped: 'Scoped', PathOnly: 'PathOnly', Via: 'Via'};
const VERBS = {fv: Verb.FilterValue, 'filter-value': Verb.FilterValue, ft: Verb.FilterType, 'filter-type': Verb.FilterType, at: Verb.AddType, 'add-type': Verb.AddType,
  rt: Verb.RemoveType, 'remove-type': Verb.RemoveType, s: Verb.Sort, sort: Verb.Sort, rv: Verb.Reverse, reverse: Verb.Reverse};
const isWs = c => /\s/.test(c);

export function split(text) {
  const raw = []; if (!text) return raw;
  let cur = '', inQ = false;
  for (const c of text) {
    if (c === '"') { inQ = !inQ; cur += c; }
    else if (!inQ && isWs(c)) { if (cur) { raw.push(cur); cur = ''; } }
    else cur += c;
  }
  if (cur) raw.push(cur);
  return raw;
}
export const stripQuotes = s => s == null ? null : s.replace(/"/g, '');

function tokenize(text) {
  const tokens = [];
  for (const raw of split(text)) {
    if (raw === '!') continue;
    const t = {neg: raw.length > 1 && raw[0] === '!', body: '', quoted: false, isVerb: false, verb: null, hasVia: false, via: null};
    t.body = t.neg ? raw.slice(1) : raw;
    t.quoted = t.body.length > 0 && t.body[0] === '"';
    if (!t.quoted && t.body.startsWith('//')) { t.isVerb = true; t.verb = Verb.FilterValue; t.hasVia = true; t.via = t.body.slice(2); }
    else if (!t.quoted && t.body.length > 0 && t.body[0] === '/') {
      const rest = t.body.slice(1), slash = rest.indexOf('/'), name = slash < 0 ? rest : rest.slice(0, slash);
      const v = Object.prototype.hasOwnProperty.call(VERBS, name) ? VERBS[name] : undefined;
      if (v !== undefined && !(v === Verb.Reverse && slash >= 0)) { t.isVerb = true; t.verb = v; if (slash >= 0) { t.hasVia = true; t.via = rest.slice(slash + 1); } }
    }
    tokens.push(t);
  }
  return tokens;
}

/** Direction word: a prefix, else a substring, of "ascending"/"descending". Returns null (not a direction) or {descending}. */
export function parseDirection(s) {
  if (!s) return null;
  s = s.toLowerCase();
  if ('ascending'.startsWith(s)) return {descending: false};
  if ('descending'.startsWith(s)) return {descending: true};
  if ('ascending'.includes(s)) return {descending: false};
  if ('descending'.includes(s)) return {descending: true};
  return null;
}

export function parse(text) {
  const plan = {rowTerms: [], columnOps: [], sort: null, reverse: false};
  const tokens = tokenize(text);
  let i = 0;
  while (i < tokens.length) {
    const t = tokens[i++];
    if (!t.isVerb) { if (t.quoted || t.body.length === 0 || t.body[0] !== '/') addFilterValue(plan, t, false); continue; }
    switch (t.verb) {
      case Verb.FilterValue:
        if (t.hasVia) {
          const term = {form: TermForm.Via, negated: t.neg, path: stripQuotes(t.via), value: null, hasValue: false, text: null};
          if (i < tokens.length && !tokens[i].isVerb) { const v = tokens[i++]; term.hasValue = true; term.value = stripQuotes(v.body); if (v.neg) term.negated = true; }
          plan.rowTerms.push(term);
        } else if (i < tokens.length && !tokens[i].isVerb) addFilterValue(plan, tokens[i++], t.neg);
        break;
      case Verb.FilterType: case Verb.AddType: case Verb.RemoveType: {
        let path = null, via = false;
        if (t.hasVia) { path = stripQuotes(t.via); via = true; }
        else if (i < tokens.length && !tokens[i].isVerb) path = stripQuotes(tokens[i++].body);
        if (path !== null && !t.neg) plan.columnOps.push({verb: t.verb, path, via});
        break;
      }
      case Verb.Sort: {
        const spec = {paths: [], descending: false};
        if (t.hasVia) { for (const p of stripQuotes(t.via).split('/')) if (p.length) spec.paths.push(p); }
        else if (i < tokens.length && !tokens[i].isVerb) spec.paths.push(stripQuotes(tokens[i++].body));
        if (spec.paths.length && i < tokens.length && !tokens[i].isVerb && !tokens[i].quoted) {
          const d = parseDirection(tokens[i].body); if (d) { spec.descending = d.descending; i++; }
        }
        if (spec.paths.length && !t.neg) plan.sort = spec;
        break;
      }
      case Verb.Reverse: if (!t.neg) plan.reverse = true; break;
    }
  }
  return plan;
}

function addFilterValue(plan, t, extraNeg) {
  let neg = t.neg || extraNeg; const body = t.body;
  if (t.quoted) { plan.rowTerms.push({form: TermForm.Text, negated: neg, text: stripQuotes(body), path: null, value: null, hasValue: false}); return; }
  const colon = body.indexOf(':');
  if (colon > 0) {
    let value = stripQuotes(body.slice(colon + 1));
    if (value.startsWith('!') && value.length > 1) { neg = true; value = value.slice(1); }
    plan.rowTerms.push({form: TermForm.Scoped, negated: neg, path: stripQuotes(body.slice(0, colon)), value, hasValue: value.length > 0, text: null});
    return;
  }
  plan.rowTerms.push({form: TermForm.PathOnly, negated: neg, path: stripQuotes(body), text: stripQuotes(body), value: null, hasValue: false});
}

// ---- value comparison (TextMatch / FieldCompare / NaturalComparer)
const NUM = /^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$/;
const dbl = s => { s = s.trim(); return NUM.test(s) ? parseFloat(s) : null; };
export function tryNumber(s) {
  if (s == null || !s.trim()) return null;
  s = s.replace(/,/g, '').replace(/\$/g, '').trim();
  if (s.endsWith('%')) { const n = dbl(s.replace(/%+$/, '')); if (n !== null) return n / 100; }
  return dbl(s);
}
export function ageSeconds(s) {
  if (s == null) return null; s = s.trim();
  if (!/^\d+[smhd]$/.test(s)) return null;
  const n = parseFloat(s.slice(0, -1));
  return n * {s: 1, m: 60, h: 3600, d: 86400}[s[s.length - 1]];
}
const sign = n => n < 0 ? -1 : n > 0 ? 1 : 0;
function naturalStr(a, b) {
  let i = 0, j = 0; const dg = c => c >= '0' && c <= '9';
  while (i < a.length && j < b.length) {
    if (dg(a[i]) && dg(b[j])) {
      const si = i; while (i < a.length && dg(a[i])) i++;
      const sj = j; while (j < b.length && dg(b[j])) j++;
      const na = a.slice(si, i).replace(/^0+/, '') || '0', nb = b.slice(sj, j).replace(/^0+/, '') || '0';
      if (na.length !== nb.length) return sign(na.length - nb.length);
      if (na !== nb) return na < nb ? -1 : 1;
    } else {
      const x = a[i].toLowerCase(), y = b[j].toLowerCase();
      if (x !== y) return x < y ? -1 : 1;
      i++; j++;
    }
  }
  return sign(a.length - b.length);
}
const PLACEHOLDER = /^(-|--|n\/a|null|none)$/i;
function nonNumeric(v) { return !v.trim() || PLACEHOLDER.test(v) || dbl(v) === null; }
export function naturalCompare(x, y) {
  if (x == null && y == null) return 0; if (x == null) return -1; if (y == null) return 1;
  const a = String(x), b = String(y), an = nonNumeric(a), bn = nonNumeric(b);
  if (an && bn) return naturalStr(a, b);
  if (an) return 1; if (bn) return -1;
  return sign(dbl(a) - dbl(b));
}
export function compareValues(a, b, descending) {
  const sa = ageSeconds(a), sb = ageSeconds(b);
  const c = sa !== null && sb !== null ? -sign(sa - sb) : naturalCompare(a, b);   // age trap: ascending means oldest first
  return descending ? -c : c;
}
/** `cell OP operand`: null when not comparable (never matches), else a boolean. */
export function compareFilter(cell, op, operand) {
  let ca = ageSeconds(cell), co = ageSeconds(operand);
  if (ca === null || co === null) { ca = tryNumber(cell); co = tryNumber(operand); if (ca === null || co === null) return null; }
  switch (op) { case '>': return ca > co; case '<': return ca < co; case '>=': return ca >= co; case '<=': return ca <= co; }
  return null;
}
const contains = (h, n) => !n || (h != null && h.toLowerCase().includes(n.toLowerCase()));
const esc = s => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
export function matchesGlob(value, pattern) {
  if (!value || !pattern) return false;
  value = value.toLowerCase(); pattern = pattern.toLowerCase();
  if (!pattern.includes('*')) return value.includes(pattern);
  return new RegExp('^' + esc(pattern).replace(/\\\*/g, '.*') + '$', 's').test(value);
}

// ---- schema
export class QuerySchema {
  constructor() { this.fields = []; this.groups = new Map(); this.groupDefaults = new Map(); this.defaultColumns = []; this.haystack = null; this.ignoreSpacesInNames = false; this.virtualFields = new Map(); }
  static fromColumns(cols) { const s = new QuerySchema(); for (const c of cols) { if (c == null || s.fields.includes(c)) continue; s.fields.push(c); s.defaultColumns.push(c); } return s; }
  addField(name, defaultColumn = true) { if (!this.fields.includes(name)) this.fields.push(name); if (defaultColumn && !this.defaultColumns.includes(name)) this.defaultColumns.push(name); return this; }
  addVirtualField(name, provider, defaultColumn = false) { this.virtualFields.set(name, provider); return this.addField(name, defaultColumn); }
  addGroup(name, subs, defaultSub = null, defaultColumns = false) {
    this.groups.set(name, [...subs]); this.groupDefaults.set(name, defaultSub ?? (subs.length ? subs[0] : null));
    if (defaultColumns) for (const s of subs) { const f = name + '.' + s; if (!this.defaultColumns.includes(f)) this.defaultColumns.push(f); }
    return this;
  }
  cellText(row, field) {
    if (this.virtualFields.has(field)) { const v = this.virtualFields.get(field)(row); return v ? String(v) : null; }
    if (!row || row[field] == null) return null;
    const s = String(row[field]); return s.length ? s : null;
  }
  allFields() { const all = [...this.fields]; for (const [g, subs] of this.groups) for (const s of subs) all.push(g + '.' + s); return all; }
  groupDefaultField(g) { const s = this.groupDefaults.get(g); return s == null || !this.groups.has(g) ? null : g + '.' + s; }
  _nc(name, needle) { if (this.ignoreSpacesInNames) { name = name.replace(/ /g, ''); needle = needle.replace(/ /g, ''); } return contains(name, needle); }
  resolve(path) {
    const r = {fields: [], bareGroups: [], any: false}; if (path == null) return r;
    const segs = this.groups.size === 0 ? [path] : path.split('.'), first = segs[0], found = new Set();
    for (const f of this.fields) if (segs.length === 1 && this._nc(f, first)) found.add(f);
    for (const [g, subs] of this.groups) {
      if (!this._nc(g, first)) continue;
      if (segs.length === 1) { r.bareGroups.push(g); for (const s of subs) found.add(g + '.' + s); }
      else if (segs.length === 2) for (const s of subs) if (segs[1] === '*' || this._nc(s, segs[1])) found.add(g + '.' + s);
    }
    r.fields = this.allFields().filter(f => found.has(f)).filter((f, i, a) => a.indexOf(f) === i);
    r.any = r.fields.length > 0; return r;
  }
  resolveSingle(path) {
    if (!path || path.includes('*')) return null;
    const r = this.resolve(path), picks = [];
    for (const f of r.fields) {
      const dot = this.groups.size === 0 ? -1 : f.indexOf('.');
      if (dot > 0 && r.bareGroups.includes(f.slice(0, dot))) { const d = this.groupDefaultField(f.slice(0, dot)); if (d != null && !picks.includes(d)) picks.push(d); }
      else if (!picks.includes(f)) picks.push(f);
    }
    return picks.length === 1 ? picks[0] : null;
  }
}

// ---- engine
const haystackOf = (row, schema) => schema.haystack ? (schema.haystack(row) ?? '') : Object.values(row).filter(v => v != null).map(String).join(' ');
function groupExists(row, schema, groups) { for (const g of groups) for (const s of schema.groups.get(g)) if (schema.cellText(row, g + '.' + s) != null) return true; return false; }
function scopedMatch(row, schema, path, value) {
  const r = schema.resolve(path ?? ''); if (!r.any) return false;
  let op = null, operand = value;
  if (value.startsWith('>=') || value.startsWith('<=')) { op = value.slice(0, 2); operand = value.slice(2); }
  else if (value.startsWith('>') || value.startsWith('<')) { op = value[0]; operand = value.slice(1); }
  for (const f of r.fields) {
    const cell = schema.cellText(row, f);
    if (op !== null) { if (cell != null && compareFilter(cell, op, operand) === true) return true; }
    else if (cell != null ? contains(cell, value) : value.length === 0) return true;
  }
  return false;
}
function evaluate(row, schema, t) {   // -> true/false, or null when inert
  switch (t.form) {
    case TermForm.Text: return contains(haystackOf(row, schema), t.text);
    case TermForm.PathOnly: { const r = schema.resolve(t.path); return r.bareGroups.length ? groupExists(row, schema, r.bareGroups) : contains(haystackOf(row, schema), t.text); }
    case TermForm.Scoped: return t.hasValue ? scopedMatch(row, schema, t.path, t.value) : null;
    case TermForm.Via: {
      if (!t.hasValue) { if (!t.path) return null; const r = schema.resolve(t.path); return r.bareGroups.length ? groupExists(row, schema, r.bareGroups) : null; }
      return scopedMatch(row, schema, t.path, t.value);
    }
  }
  return null;
}
const termMatches = (row, schema, t) => { const p = evaluate(row, schema, t); return p === null ? true : (t.negated ? !p : p); };
const isGroupField = (f, r) => { const d = f.indexOf('.'); return d > 0 && r.bareGroups.includes(f.slice(0, d)); };
const groupDefault = (schema, r) => r.bareGroups.map(g => schema.groupDefaultField(g)).filter(d => d != null);
function filterField(schema, t) {
  const pendingOrValue = r => {
    if (!t.hasValue) return r.fields.length === 1 ? r.fields : (r.bareGroups.length === 1 ? groupDefault(schema, r) : []);
    return r.bareGroups.length ? groupDefault(schema, r).concat(r.fields.filter(f => !isGroupField(f, r))) : r.fields;
  };
  switch (t.form) {
    case TermForm.Scoped: return pendingOrValue(schema.resolve(t.path ?? ''));
    case TermForm.Via: return !t.path && !t.hasValue ? [] : pendingOrValue(schema.resolve(t.path ?? ''));
    case TermForm.PathOnly: { const r = schema.resolve(t.path); return r.bareGroups.length ? groupDefault(schema, r) : []; }
  }
  return [];
}
const valuePattern = (cell, pattern) => cell != null && (pattern.includes('*') ? matchesGlob(cell, pattern) : contains(cell, pattern));
function computeColumns(rows, schema, plan, filterFields) {
  let shown = [...schema.defaultColumns];
  for (const op of plan.columnOps) {
    const r = schema.resolve(op.path), fields = r.fields;
    if (op.verb === Verb.FilterType && op.via && !r.any && op.path) { shown = schema.allFields().filter(f => rows.some(row => valuePattern(schema.cellText(row, f), op.path))); continue; }
    if (op.verb === Verb.FilterType) shown = shown.filter(f => fields.includes(f));
    else if (op.verb === Verb.AddType) { for (const f of fields) if (!shown.includes(f)) shown.push(f); }
    else if (op.verb === Verb.RemoveType) shown = shown.filter(f => !fields.includes(f));
  }
  for (const t of plan.rowTerms) for (const n of filterField(schema, t)) if (!filterFields.includes(n)) filterFields.push(n);
  for (const n of filterFields) if (!shown.includes(n)) shown.push(n);
  return shown;
}
export function apply(rows, schema, plan) {
  let keep = [];
  for (let i = 0; i < rows.length; i++) { let ok = true; for (const t of plan.rowTerms) if (!termMatches(rows[i], schema, t)) { ok = false; break; } if (ok) keep.push(i); }
  let keys = null;
  if (plan.sort && plan.sort.paths.length) { keys = []; for (const p of plan.sort.paths) { const f = schema.resolveSingle(p); if (f == null) { keys = null; break; } keys.push(f); } }
  if (keys) {
    const desc = plan.sort.descending, cache = new Map();
    for (const idx of keep) cache.set(idx, keys.map(k => schema.cellText(rows[idx], k)));
    keep.sort((a, b) => { for (let k = 0; k < keys.length; k++) { const c = compareValues(cache.get(a)[k], cache.get(b)[k], desc); if (c) return c; } return a - b; });
  }
  if (plan.reverse) keep.reverse();
  const res = {rows: keep.map(i => rows[i]), rowIndices: keep, columns: [], ordersRows: keys != null || plan.reverse, filterFields: []};
  res.columns = computeColumns(res.rows, schema, plan, res.filterFields);
  return res;
}
export const run = (rows, schema, query) => apply(rows, schema, parse(query));
/** Schema from the column names of a table; spaces in names are ignored so `type name` reaches `TypeName`. */
export const schemaFor = cols => { const s = QuerySchema.fromColumns(cols); s.ignoreSpacesInNames = true; return s; };
