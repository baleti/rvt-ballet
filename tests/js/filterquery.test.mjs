// Port of revit-ballet core/tests QueryParserTests, QueryEngineTests, QueryMigrationTests (same fixtures, same expectations).
import test from 'node:test';
import assert from 'node:assert/strict';
import { parse, split, run, QuerySchema, TermForm, Verb } from '../../web/filterquery.js';

const row = (...kv) => { const d = {}; for (let i = 0; i < kv.length; i += 2) d[kv[i]] = kv[i + 1]; return d; };
const ELEMENTS = () => [
  row('Mark', 'D1', 'Type Name', 'Single Flush 900', 'Level', 'Level 1', 'Area', '1.89', 'Count', '4', 'Comments', 'fire rated'),
  row('Mark', 'D10', 'Type Name', 'Double Glazed 1800', 'Level', 'Level 10', 'Area', '3.24', 'Count', '12', 'Comments', ''),
  row('Mark', 'D2', 'Type Name', 'Single Flush 900', 'Level', 'Level 2', 'Area', '1.89', 'Count', '2', 'Comments', 'needs check'),
  row('Mark', 'W1', 'Type Name', 'Fixed 1200x1500', 'Level', 'Level 1', 'Area', '1.80', 'Count', '30', 'Comments', 'fire rated glass'),
  row('Mark', 'W2', 'Type Name', 'Casement 600x900', 'Level', 'Level 2', 'Area', '0.54', 'Count', '7', 'Comments', null)];
const ESCHEMA = () => QuerySchema.fromColumns(['Mark', 'Type Name', 'Level', 'Area', 'Count', 'Comments']);
const WINDOWS = () => [
  row('title', 'Alacritty', 'workspace', '1', 'age', '30s', 'tmux.session', 'main', 'tmux.title', 'build', 'claude.title', 'ovh proposal', 'claude.contents', 'write the OVH mail'),
  row('title', 'Firefox', 'workspace', '2', 'age', '5m'),
  row('title', 'Emacs', 'workspace', '10', 'age', '3h', 'tmux.session', 'notes', 'tmux.title', 'journal'),
  row('title', 'Alacritty', 'workspace', '2', 'age', '2d', 'claude.title', 'dsl design', 'claude.contents', 'ovh is mentioned here too')];
const WSCHEMA = () => new QuerySchema().addField('title').addField('workspace', false).addField('age', false)
  .addGroup('tmux', ['session', 'title'], 'session').addGroup('claude', ['title', 'contents'], 'contents');
const E = q => run(ELEMENTS(), ESCHEMA(), q), W = q => run(WINDOWS(), WSCHEMA(), q);
const marks = r => r.rows.map(x => x.Mark), titles = r => r.rows.map(x => x.title + ('workspace' in x ? '@' + x.workspace : ''));
const M = q => marks(E(q)), T = q => titles(W(q)), sorted = a => [...a].sort();
const eq = assert.deepEqual;

// ---------- parser
test('empty query is an empty plan', () => {
  for (const q of ['', null, '   ']) { const p = parse(q); eq(p.rowTerms, []); eq(p.columnOps, []); assert.equal(p.sort, null); assert.equal(p.reverse, false); }
});
test('bare words are PathOnly terms', () => { const p = parse('foo bar'); assert.equal(p.rowTerms.length, 2); assert.ok(p.rowTerms.every(t => t.form === TermForm.PathOnly)); eq(p.rowTerms.map(t => t.text), ['foo', 'bar']); });
test('fv and bare word are the same', () => {
  const b = parse('foo').rowTerms[0];
  for (const q of ['/fv foo', '/filter-value foo']) { const a = parse(q).rowTerms[0]; assert.equal(a.form, b.form); assert.equal(a.text, b.text); assert.equal(a.negated, b.negated); }
});
for (const [v, e] of [['/ft', Verb.FilterType], ['/filter-type', Verb.FilterType], ['/at', Verb.AddType], ['/add-type', Verb.AddType], ['/rt', Verb.RemoveType], ['/remove-type', Verb.RemoveType]])
  test('column verb ' + v, () => { const op = parse(v + ' name').columnOps[0]; assert.equal(op.verb, e); assert.equal(op.path, 'name'); assert.equal(op.via, false); });
for (const q of ['/FV foo', '/Fv foo', '/fvx foo', '/filter foo', '/f foo'])
  test('verb names exact: ' + q, () => { const p = parse(q); assert.equal(p.rowTerms.length, 1); assert.equal(p.rowTerms[0].text, 'foo'); eq(p.columnOps, []); });
for (const q of ['/', '/f', '/xyz', '/ft', '/s', '!', '!!'])
  test('half typed inert: ' + q, () => { const p = parse(q); assert.equal(p.rowTerms.filter(t => t.form === TermForm.Text).length, 0); assert.equal(p.sort, null); eq(p.columnOps, []); });
test('via form equals colon form', () => {
  const v = parse('/fv/title foo').rowTerms[0]; assert.equal(v.form, TermForm.Via); assert.equal(v.path, 'title'); assert.equal(v.value, 'foo'); assert.ok(v.hasValue);
  const c = parse('/fv title:foo').rowTerms[0]; assert.equal(c.form, TermForm.Scoped); assert.equal(c.path, 'title'); assert.equal(c.value, 'foo');
});
test('double slash is fv via', () => {
  const t = parse('//claude.title ovh').rowTerms[0]; assert.equal(t.form, TermForm.Via); assert.equal(t.path, 'claude.title'); assert.equal(t.value, 'ovh');
  const lone = parse('//').rowTerms[0]; assert.equal(lone.path, ''); assert.equal(lone.hasValue, false);
});
test('via with no value is pending', () => { assert.equal(parse('//tokens').rowTerms[0].hasValue, false); assert.equal(parse('//tokens /s name').rowTerms[0].hasValue, false); });
test('via value owns next token', () => { const t = parse('//path /etc').rowTerms[0]; assert.ok(t.hasValue); assert.equal(t.value, '/etc'); });
test('arity is a ceiling', () => { const p = parse('/ft name blender /fv x'); assert.equal(p.columnOps[0].path, 'name'); eq(p.rowTerms.map(t => t.text), ['blender', 'x']); });
test('sort conditional direction', () => {
  const p = parse('/sort age descending'); eq(p.sort.paths, ['age']); assert.ok(p.sort.descending);
  const q = parse('/s name blender'); eq(q.sort.paths, ['name']); assert.equal(q.sort.descending, false); assert.equal(q.rowTerms[0].text, 'blender');
});
for (const [w, d] of [['asc', false], ['a', false], ['ascending', false], ['desc', true], ['de', true], ['d', true], ['descending', true]])
  test('direction word ' + w, () => { const p = parse('/s name ' + w); assert.equal(p.sort.descending, d); eq(p.rowTerms, []); });
test('via sort chains keys', () => { const p = parse('/sort/tokens/title desc'); eq(p.sort.paths, ['tokens', 'title']); assert.ok(p.sort.descending); });
test('last sort wins, reverse idempotent', () => { const p = parse('/s a /s b desc /rv /rv'); eq(p.sort.paths, ['b']); assert.ok(p.sort.descending); assert.ok(p.reverse); });
test('negation spellings', () => {
  for (const q of ['!foo', '!"foo bar"', '!//path x', '!/fv/path x', '!/fv path:x', '//path !x', '!//path !x']) assert.ok(parse(q).rowTerms[0].negated, q);
  assert.equal(parse('a!b').rowTerms[0].negated, false);
});
test('negated column/order verbs inert but consume args', () => { const p = parse('!/ft name !/s age !/rv'); eq(p.columnOps, []); assert.equal(p.sort, null); assert.equal(p.reverse, false); eq(p.rowTerms, []); });
test('quoted tokens are never commands', () => { const p = parse('"//foo" "/fv"'); eq(p.rowTerms.map(t => t.text), ['//foo', '/fv']); assert.ok(p.rowTerms.every(t => t.form === TermForm.Text)); });
test('quoted value keeps whitespace and colons', () => {
  const t = parse('/fv title:"imperial rome"').rowTerms[0]; assert.equal(t.path, 'title'); assert.equal(t.value, 'imperial rome');
  assert.equal(parse('//title "a b"').rowTerms[0].value, 'a b');
  const v = parse('"10:30"').rowTerms[0]; assert.equal(v.form, TermForm.Text); assert.equal(v.text, '10:30');
});
test('unterminated quote runs to the end', () => { const p = parse('foo "bar baz'); assert.equal(p.rowTerms.length, 2); assert.equal(p.rowTerms[1].text, 'bar baz'); });
test('comparison value spellings', () => { assert.equal(parse('//area >1.5').rowTerms[0].value, '>1.5'); assert.equal(parse('/fv area:<=2').rowTerms[0].value, '<=2'); });
test('column verb via forms', () => { const p = parse('/ft/claude /at/claude.* /rt/tmux.session'); eq(p.columnOps.map(o => o.path), ['claude', 'claude.*', 'tmux.session']); assert.ok(p.columnOps.every(o => o.via)); });
test('split respects quotes mid token', () => eq(split('a title:"x y" b'), ['a', 'title:"x y"', 'b']));
test('reverse with via path is not a verb', () => assert.equal(parse('/rv/x').reverse, false));

// ---------- engine: rows
test('empty query keeps everything', () => { const r = E(''); eq(marks(r), ['D1', 'D10', 'D2', 'W1', 'W2']); eq(r.columns, ['Mark', 'Type Name', 'Level', 'Area', 'Count', 'Comments']); eq(r.filterFields, []); });
test('bare words substrings', () => { eq(M('single'), ['D1', 'D2']); eq(M('SINGLE fire'), ['D1']); eq(M('flush'), ['D1', 'D2']); });
test('and not or', () => { eq(M('single casement'), []); eq(M('single 900'), ['D1', 'D2']); });
test('quoted phrase contiguous', () => { eq(M('"single flush"'), ['D1', 'D2']); eq(M('"single 900"'), []); eq(M('"fire rated" level').slice(0, 1), ['D1']); });
test('scoped value filters one field', () => { eq(M('/fv level:"level 2"'), ['D2', 'W2']); eq(M('//level "level 1"'), ['D1', 'D10', 'W1']); eq(M('//type single'), ['D1', 'D2']); });
test('path segments are substrings, unioned', () => { eq(M('//e fire'), ['D1', 'W1']); eq(M('//e glaz'), ['D10']); eq(M('//e 30'), []); eq(M('//count 30'), ['W1']); });
test('unresolved complete path narrows to nothing', () => { eq(M('//zzz foo'), []); eq(M('/fv zzz:foo'), []); });
test('still typing is inert', () => { for (const q of ['//', '//level', '/fv level:', '/', '/f', '/ft ', '!', '//level !']) assert.equal(E(q).rows.length, 5, q); });
test('colon and via agree', () => { eq(M('/fv level:2'), M('/fv/level 2')); eq(M('/fv level:2'), M('//level 2')); });
test('comparisons numeric only', () => {
  eq(sorted(M('//count >5')), ['D10', 'W1', 'W2']); eq(sorted(M('//area <=1.89')), ['D1', 'D2', 'W1', 'W2']); eq(M('//area >3'), ['D10']);
  eq(M('//mark >5'), []); eq(sorted(M('//count <10')), ['D1', 'D2', 'W2']);
});
test('comparison operators exact', () => { eq(sorted(M('//count >=2')), ['D1', 'D10', 'D2', 'W1', 'W2']); eq(M('//count <=2'), ['D2']); eq(sorted(M('//count <5')), ['D1', 'D2']); });
// negation
for (const p of ['single', '"fire rated"', '//level 1', '/fv level:2', '//count >5', '//zzz foo', '//mark >5', '//comments fire'])
  test('negation is exact complement: ' + p, () => { const pos = M(p), neg = M('!' + p); assert.equal(pos.length + neg.length, 5); assert.deepEqual(pos.filter(x => neg.includes(x)), []); });
test('negation examples', () => {
  eq(M('!single'), ['D10', 'W1', 'W2']); eq(M('!zzz'), ['D1', 'D10', 'D2', 'W1', 'W2']); eq(M('!//comments "fire rated"'), ['D10', 'D2', 'W2']);
  eq(M('//count !>5'), ['D1', 'D2']); eq(M('!//count >5'), ['D1', 'D2']); eq(M('!//count <5'), ['D10', 'W1', 'W2']);
});
test('negated terms and with positive', () => eq(M('single !//level "level 1"'), ['D2']));
test('purely negative query', () => eq(M('!door !glazed !single'), ['W1', 'W2']));
test('quoted bang is literal', () => { const r = run([row('t', 'important'), row('t', '!important')], QuerySchema.fromColumns(['t']), '"!important"'); assert.equal(r.rows.length, 1); assert.equal(r.rows[0].t, '!important'); });
// groups
test('group existence filter', () => { eq(T('//claude'), ['Alacritty@1', 'Alacritty@2']); eq(T('//tmux'), ['Alacritty@1', 'Emacs@10']); eq(T('!//claude !//tmux'), ['Firefox@2']); eq(T('!//claude'), ['Firefox@2', 'Emacs@10']); });
test('bare group scope searches every subfield', () => { eq(T('//claude ovh'), ['Alacritty@1', 'Alacritty@2']); eq(T('//claude.title ovh'), ['Alacritty@1']); eq(T('//claude.contents mentioned'), ['Alacritty@2']); eq(T('//cla.cont mentioned'), ['Alacritty@2']); });
test('negated group scope', () => eq(T('!//claude ovh'), ['Firefox@2', 'Emacs@10']));
test('flat path-only is free text, group is existence', () => { eq(T('emacs'), ['Emacs@10']); eq(T('claude'), ['Alacritty@1', 'Alacritty@2']); });
test('colon spelling of group scope', () => { eq(T('//tmux.session main'), T('/fv tmux.session:main')); eq(T('/fv tmux:main'), ['Alacritty@1']); });
// columns
test('ft intersects, at adds, rt subtracts', () => {
  eq(E('/ft mark /at level').columns, ['Mark', 'Level']); eq(E('/ft "type name" /at area').columns, ['Type Name', 'Area']);
  eq(E('/rt comments').columns, ['Mark', 'Type Name', 'Level', 'Area', 'Count']); eq(E('/filter-type mark /add-type level').columns, ['Mark', 'Level']);
});
test('column verbs order sensitive', () => { eq(W('/ft claude /at workspace').columns, ['workspace']); eq(W('/at workspace /ft claude').columns, []); });
test('bare group as column path', () => {
  const c = W('/at claude').columns; eq(c, ['title', 'claude.title', 'claude.contents']); eq(W('/at claude.*').columns, c); eq(W('/at claude.title').columns, ['title', 'claude.title']);
});
test('adding shown / removing hidden is a no-op', () => eq(E('/at mark /rt zzz').columns, ['Mark', 'Type Name', 'Level', 'Area', 'Count', 'Comments']));
test('column verbs never change rows', () => assert.equal(E('/ft mark /rt level /at count').rows.length, 5));
test('filtered fields auto shown', () => { const r = E('/ft mark //comments fire'); eq(r.columns, ['Mark', 'Comments']); eq(r.filterFields, ['Comments']); assert.ok(E('/rt comments //comments fire').columns.includes('Comments')); });
test('pending via auto shows unambiguous field only', () => {
  const all = ['Mark', 'Type Name', 'Level', 'Area', 'Count', 'Comments'];
  assert.ok(E('//comments').columns.includes('Comments')); eq(E('//c').columns, all); eq(E('//zzz').columns, all); eq(E('//').columns, all);
});
test('negated filter fields auto shown', () => assert.ok(W('!//claude').columns.includes('claude.contents')));
test('ft via value pattern discovers columns', () => {
  eq(E('/ft/1200').columns, ['Type Name']); eq(E('/ft/*1200*').columns, ['Type Name']); eq(E('/ft/1200*').columns, []); eq(E('/ft/fire*').columns, ['Comments']);
  eq(E('/ft/level*').columns, ['Level']); eq(E('/ft/1.89').columns, ['Area']); eq(E('/ft mark /ft/fire*').columns, ['Comments']);
});
// order
test('sort numbers numerically', () => { eq(M('/s count'), ['D2', 'D1', 'W2', 'D10', 'W1']); eq(M('/s count desc'), ['W1', 'D10', 'W2', 'D1', 'D2']); });
test('sort text naturally', () => { eq(M('/s mark'), ['D1', 'D2', 'D10', 'W1', 'W2']); eq(M('/s mark descending'), ['W2', 'W1', 'D10', 'D2', 'D1']); });
test('multi key sort', () => { eq(M('/s/area/mark'), ['W2', 'W1', 'D1', 'D2', 'D10']); eq(M('/s/area/mark desc'), ['D10', 'D2', 'D1', 'W1', 'W2']); });
test('sort is stable', () => eq(M('/s area'), ['W2', 'W1', 'D1', 'D2', 'D10']));
test('last sort wins', () => eq(M('/s count'), M('/s mark /s count')));
test('reverse', () => { eq(M('/rv'), ['W2', 'W1', 'D2', 'D10', 'D1']); eq(M('/rv'), M('/rv /rv /reverse')); eq(M('/s count desc'), M('/s count /rv')); });
test('sort and filter independent', () => { eq(M('single /s count'), ['D2', 'D1']); eq(M('/s count single'), ['D2', 'D1']); eq(M('/s mark blender'), []); });
test('sort name blender sorts and filters', () => {
  const r = run([row('name', 'b blender'), row('name', 'a blender'), row('name', 'c')], QuerySchema.fromColumns(['name']), '/s nam blen');
  eq(r.rows.map(x => x.name), ['a blender', 'b blender']);
});
test('unresolvable or ambiguous sort key is inert', () => { for (const q of ['/s zzz', '/s e', '/s/count/zzz']) eq(M(q), M('')); });
test('age sorts by seconds with the direction trap', () => { eq(T('/s age'), ['Alacritty@2', 'Emacs@10', 'Firefox@2', 'Alacritty@1']); eq(T('/s age desc'), ['Alacritty@1', 'Firefox@2', 'Emacs@10', 'Alacritty@2']); });
test('age comparison filter', () => { eq(T('//age >1h'), ['Emacs@10', 'Alacritty@2']); eq(T('//age <1h'), ['Alacritty@1', 'Firefox@2']); });
test('group as sort key is its default subfield', () => { eq(W('/s claude').rowIndices, W('/s claude.contents').rowIndices); eq(W('/s claude.*').rowIndices, [0, 1, 2, 3]); });
test('row indices point back', () => { const r = E('single /s count'); eq(r.rowIndices, [2, 0]); eq(marks(r), ['D2', 'D1']); });
// host extensions
const withSet = f => { const s = ESCHEMA(); s.addVirtualField('Set', f); return s; };
test('virtual field filterable', () => {
  const s = withSet(r => r.Mark === 'D1' || r.Mark === 'W1' ? 'doors and windows|fire' : (r.Mark === 'D2' ? 'doors and windows' : null)), rows = ELEMENTS();
  eq(marks(run(rows, s, '//set "doors and"')), ['D1', 'D2', 'W1']); eq(marks(run(rows, s, '//set fire')), ['D1', 'W1']);
  eq(marks(run(rows, s, '!//set fire')), ['D10', 'D2', 'W2']); eq(marks(run(rows, s, '//set nonexistent')), []);
});
test('virtual field not in haystack but auto shown', () => {
  const s = withSet(() => 'secretset'), rows = ELEMENTS();
  eq(marks(run(rows, s, 'secretset')), []); const r = run(rows, s, '//set secret'); assert.equal(r.rows.length, 5); assert.ok(r.columns.includes('Set')); assert.ok(!run(rows, s, '').columns.includes('Set'));
});
test('virtual field sortable and showable', () => {
  const o = {D1: 'b', D10: 'a', D2: 'c', W1: 'e', W2: 'd'}, r = run(ELEMENTS(), withSet(x => o[x.Mark]), '/s set /at set');
  eq(marks(r), ['D10', 'D1', 'D2', 'W2', 'W1']); assert.ok(r.columns.includes('Set'));
});
test('ignore spaces in names', () => {
  const rows = [row('TypeName', 'Single Flush', 'Mark', 'D1')], camel = QuerySchema.fromColumns(['TypeName', 'Mark']); camel.ignoreSpacesInNames = true;
  assert.equal(run(rows, camel, '//"type name" flush').rows.length, 1); eq(run(rows, camel, '/ft "type name"').columns, ['TypeName']);
  const sp = [row('Type Name', 'Single Flush')], s2 = QuerySchema.fromColumns(['Type Name']); s2.ignoreSpacesInNames = true;
  assert.equal(run(sp, s2, '//typename flush').rows.length, 1); assert.equal(run(sp, s2, '//"type name" flush').rows.length, 1);
  assert.equal(run(rows, QuerySchema.fromColumns(['TypeName']), '//"type name" flush').rows.length, 0);
});
test('ordersRows flag', () => { assert.equal(E('single').ordersRows, false); assert.equal(E('/s zzz').ordersRows, false); assert.equal(E('/s count').ordersRows, true); assert.equal(E('/rv').ordersRows, true); });
// migration (old DataGrid spelling -> canonical): the rows the old engine returned
const MIG = [['single', 'D1,D2'], ['single 900', 'D1,D2'], ['SINGLE', 'D1,D2'], ['zzz', ''], ['!single', 'D10,W1,W2'], ['!door !glazed', 'D1,D2,W1,W2'], ['fire !glass', 'D1'],
  ['"single flush"', 'D1,D2'], ['"fire rated"', 'D1,W1'], ['//level 2', 'D2,W2'], ['/fv level:2', 'D2,W2'], ['/fv/level 2', 'D2,W2'], ['//mark d', 'D1,D10,D2'],
  ['//"type name" flush', 'D1,D2'], ['//comments fire', 'D1,W1'], ['!//comments fire', 'D10,D2,W2'], ['//level 2 single', 'D2'], ['//level 1 !//comments fire', 'D10'],
  ['//area >1.8', 'D1,D10,D2'], ['//area <2', 'D1,D2,W1,W2'], ['//count >5', 'D10,W1,W2'], ['//count <10', 'D1,D2,W2'], ['!//count >5', 'D1,D2']];
for (const [q, exp] of MIG) test('migration rows: ' + q, () => eq(M(q), exp ? exp.split(',') : []));
for (const [q, cols] of [['/ft mark', 'Mark'], ['/ft mark /at level', 'Level,Mark'], ['/ft "type name"', 'Type Name'], ['/ft count /at area /at comments', 'Area,Comments,Count']])
  test('migration columns: ' + q, () => eq([...E(q).columns].sort(), cols.split(',')));
