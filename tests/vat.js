const full = {generated_at: '2026-01-01T00:00:00+00:00', count: 1, dic: ['00000001']};
const partial = Object.assign({}, full, {partial: true, dic: [], count: 0,
  covered: ['00000001', '22222222'], unregistered: ['22222222']});
const boundary = Date.parse('2026-01-04T00:00:00Z');
const cases = [
  ['S2', 'listed', 'CZ00000001', full, boundary + 1],
  ['S4', 'ok', 'CZ22222222', full, boundary],
  ['S1', 'unknown', '22222222', full, boundary + 1],
  ['S1', 'unknown', '22222222', null],
  ['S1', 'unknown', '22222222', full, 0],
  ['S1', 'unknown', '22222222', Object.assign({}, full, {count: 2})],
  ['S1', 'unknown', '22222222', Object.assign({}, full, {generated_at: 'bad'})],
  ['S1', 'unknown', '33333333', partial],
  ['S1', 'unknown', 'CZ00000001', partial],
  ['S2', 'listed', '00000001', {...full, partial: true}],
  ['S2', 'listed', '00000001', {...full, count: 2}],
  ['S1', 'unknown', '22222222', {...full, covered: ['22222222']}],
  ['S1', 'unknown', '22222222', {...full, unregistered: []}],
  ['S1', 'unknown', '22222222', {...full, complete: false}],
  ['S1', 'unknown', '22222222', {...full, dic: ['00000001', '00000001'], count: 2}],
  ['S1', 'unknown', '888888888', {...full, dic: ['888888888']}],
  ['S1', 'unknown', 'CZ9999999999', full],
  ['S1', 'unknown', '6990000000', full],
  ['S4', 'ok', 'CZ699000000', full],
  ['S2', 'listed', '699000000', {...full, dic: ['699000000']}],
  ['S1', 'unknown', 'CZ00000001', partial, boundary + 1],
  ['S3', 'unregistered', '22222222', partial],
  ['S3', 'noDic', null, null],
  ['S2', 'noDic', null, null, boundary, true],
  ['S1', 'ok', '22222222', full, boundary, false, true],
  ['S2', 'listed', '00000001', full, boundary, false, true],
  ['S4', 'ok', 'CZ22222222', full, boundary, false, false, 'CZ699000000', true],
  ['S4', 'ok', null, full, boundary, false, false, 'CZ699000000', true],
  ['S3', 'noDic', null, full, boundary, false, false, 'CZ699000000', false],
  ['S2', 'listed', 'CZ22222222', {...full, dic: ['699000000']}, boundary, false, false, 'CZ699000000', true],
  ['S2', 'listed', 'CZ00000001', full, boundary, false, false, 'CZ699000000', true],
  ['S1', 'unknown', '22222222', partial, boundary, false, false, 'CZ699000000', true],
  ['S3', 'unregistered', 'CZ22222222', full, boundary, false, false, undefined, false, false],
  ['S4', 'ok', 'CZ22222222', full, boundary, false, false, 'CZ699000000', true, false],
  ['S2', 'listed', 'CZ00000001', full, boundary, false, false, undefined, false, false],
  ['S1', 'ok', 'CZ22222222', full, boundary, false, true, undefined, false, true]
];
cases.forEach(([rule, vat, id, data, now = boundary, stopped, warning, group, member, registered], i) => {
  const result = decide(id, data, now, stopped, warning, group, member, registered);
  if (result.rule !== rule || result.vat !== vat) throw Error('Case ' + i + ': ' + JSON.stringify(result));
});
// The list is read from two addresses (runs in Node; osascript skips the asynchronous part).
(async () => {
  const answer = body => Promise.resolve({ok: true, status: 200, json: () => Promise.resolve(body)});
  const refused = status => Promise.resolve({ok: false, status});
  const sources = [['own', 'own'], ['raw', 'raw']];
  const load = (replies, now = boundary) => loadVat(sources, url => replies[url](), now);
  const check = (ok, what, list) => { if (!ok) throw Error(what + ': ' + JSON.stringify(list)); };
  let list = await load({own: () => answer(full), raw: () => refused(429)});
  check(!list.problem && decide('CZ22222222', list.data, boundary).rule === 'S4', 'raw 429, own site works', list);
  list = await load({own: () => refused(404), raw: () => refused(429)});
  check(!list.data && list.problem.includes('HTTP 404') && list.problem.includes('HTTP 429'), 'both refused', list);
  check(decide('CZ22222222', list.data, boundary).rule === 'S1', 'both refused is S1', list);
  const old = {...full, generated_at: '2025-12-20T00:00:00Z', count: 1, dic: ['22222222']};
  list = await load({own: () => answer(old), raw: () => answer(full)});
  check(list.data === full, 'newest usable copy wins', list);
  list = await load({own: () => answer(old), raw: () => Promise.reject(new TypeError('Load failed'))});
  check(list.problem.includes('out of date') && decide('22222222', list.data, boundary).rule === 'S2', 'old copy still stops', list);
  console.log('list cases passed');
})();

cases.length + ' cases passed';
