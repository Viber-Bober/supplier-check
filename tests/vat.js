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
  ['S2', 'listed', '00000001', full, boundary, false, true]
];
cases.forEach(([rule, vat, id, data, now = boundary, stopped, warning], i) => {
  const result = decide(id, data, now, stopped, warning);
  if (result.rule !== rule || result.vat !== vat) throw Error('Case ' + i + ': ' + JSON.stringify(result));
});
cases.length + ' cases passed';
