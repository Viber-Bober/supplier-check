'use strict';

function vatStatus(dic, data, now) {
  if (!dic) return 'noDic';
  const id = String(dic).trim().toUpperCase().replace(/^CZ/, '');
  const valid = n => typeof n === 'string' && /^(?:[0-9]{8}|699[0-9]{6})$/.test(n);
  if (!valid(id) || !data || !Array.isArray(data.dic)) return 'unknown';
  if (data.dic.includes(id)) return 'listed';

  const age = now - Date.parse(data.generated_at);
  if (!(age >= 0 && age <= 72 * 3600000)) return 'unknown';
  if (Array.isArray(data.unregistered) && data.unregistered.includes(id)) return 'unregistered';
  if (data.partial !== undefined || data.covered !== undefined || data.unregistered !== undefined ||
      data.complete === false || data.incomplete === true || !data.count ||
      data.count !== data.dic.length || !data.dic.every(valid) ||
      new Set(data.dic).size !== data.count) {
    return 'unknown';
  }
  return 'ok';
}

// group: VAT group number from ARES. member: ARES reports that membership as active.
// registered: false when ARES reports no active VAT registration of the company itself.
function decide(dic, data, now, stopped, insolvency, group, member, registered) {
  const own = vatStatus(dic, data, now);
  const grp = group ? vatStatus(group, data, now) : null;
  let vat = own;
  if (own === 'listed' || grp === 'listed') vat = 'listed';
  else if (grp === 'unknown') vat = 'unknown';
  else if (grp === 'ok' && member && own !== 'unknown') vat = 'ok';
  else if (own === 'ok' && registered === false) vat = 'unregistered';
  let rule = 'S4';
  if (stopped || vat === 'listed') rule = 'S2';
  else if (insolvency || vat === 'unknown') rule = 'S1';
  else if (vat === 'noDic' || vat === 'unregistered') rule = 'S3';
  return {rule, vat};
}

// Why this copy of the list cannot give OK; '' when it can.
function listProblem(data, now) {
  if (!data || !Array.isArray(data.dic) || Number.isNaN(Date.parse(data.generated_at))) return 'the list has an invalid format';
  const age = now - Date.parse(data.generated_at);
  if (age < 0) return 'the list is dated in the future, check the clock on your computer';
  if (age > 72 * 3600000) return 'the list is out of date: it is ' + Math.ceil(age / 3600000) + ' h old, the limit is 72 h';
  if (data.partial !== undefined || data.complete === false || data.incomplete === true
      || !data.count || data.count !== data.dic.length) return 'the list is incomplete';
  return '';
}

// answers: {from, data} or {from, error}. The newest usable copy wins; with no usable copy the newest readable
// one is kept, so that a listed number still stops.
function pickList(answers, now) {
  const time = a => Date.parse(a.data.generated_at) || 0;
  const readable = answers.filter(a => a.data && Array.isArray(a.data.dic)).sort((a, b) => time(b) - time(a));
  const best = readable.find(a => !listProblem(a.data, now)) || readable[0];
  if (best) return {data: best.data, problem: listProblem(best.data, now)};
  const why = answers.map(a => a.from + ': ' + (a.error || 'invalid reply')).join('; ');
  return {data: null, problem: 'the list could not be downloaded (' + why + ')'};
}

// sources: [name, url] pairs. All are asked at once; one failing source does not matter.
async function loadVat(sources, fetcher, now) {
  const answers = await Promise.all(sources.map(async ([from, url]) => {
    try {
      const response = await fetcher(url);
      if (!response.ok) return {from, error: 'HTTP ' + response.status};
      return {from, data: await response.json()};
    } catch (error) {
      return {from, error: error && error.name === 'TimeoutError' ? 'timed out'
        : error instanceof SyntaxError ? 'invalid reply' : 'connection failed'};
    }
  }));
  return pickList(answers, now);
}
