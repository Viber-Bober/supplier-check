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

function decide(dic, data, now, stopped, insolvency) {
  const vat = vatStatus(dic, data, now);
  let rule = 'S4';
  if (stopped || vat === 'listed') rule = 'S2';
  else if (insolvency || vat === 'unknown') rule = 'S1';
  else if (vat === 'noDic' || vat === 'unregistered') rule = 'S3';
  return {rule, vat};
}
