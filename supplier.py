"""Czech supplier check: VAT payer reliability and published bank accounts (tax administration SOAP
service), ARES record (asked live, or passed in as a file), rules S1-S4, SQLite history, one card per firm.

  python3 supplier.py check 45274649
  python3 supplier.py check 45274649 --account 123456-1234567890/0100 --ares ares.json
  python3 supplier.py test-icos          (three sample company numbers)

Only legal entities (8-digit ICO). The assistant never approves a supplier: a person decides.
"""
import argparse
import hashlib
import json
import re
import sqlite3
import time
import unicodedata
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
URL = 'https://adisrws.mfcr.cz/dpr/axis2/services/rozhraniCRPDPH.rozhraniCRPDPHSOAP'
NS = 'http://adis.mfcr.cz/rozhraniCRPDPH/'
ACTION = NS + 'getStatusNespolehlivySubjektRozsirenyV2'
RULES_VERSION = 'cz-3'
RULES = """CZECH SUPPLIER RULES (not the policy of any particular company), version cz-3
S1 cannot be completed: ARES or the tax service did not answer or does not know the number, or ARES shows an
   insolvency-register record.
S2 stop, head of purchasing: the own tax number or the VAT group number is published as unreliable VAT payer
   or unreliable person, or the firm is in liquidation or has ceased to exist (name or ARES record).
S3 flag, buyer: the number is not a registered VAT subject and the firm is not in an active VAT group (ARES knows
   the firm), or the account to be paid is not among the published accounts (own or group).
Membership in an active VAT group is noted on the card. It is not a warning.
S4 no flags found. Never "reliable" or "safe to sign".
When several apply: S2, then S1, then S3, then S4.
"""
ARES_URL = 'https://ares.gov.cz/ekonomicke-subjekty-v-be/rest/ekonomicke-subjekty/'
NOT_CHECKED = ['insolvency register (ISIR)', 'EU and Czech sanctions lists', 'owners', 'court registers', 'news']
_last = [0.0]


def now():
    return datetime.now(timezone.utc).replace(microsecond=0)


def valid_ico(ico):
    """Check digit of a Czech company number (mod 11)."""
    if not re.fullmatch(r'\d{8}', ico):
        return False
    total = sum(int(d) * w for d, w in zip(ico[:7], range(8, 1, -1)))
    return (11 - total % 11) % 10 == int(ico[7])


def envelope(dics):
    body = ''.join(f'<roz:dic>{d}</roz:dic>' for d in dics)
    return ('<?xml version="1.0" encoding="utf-8"?><soapenv:Envelope '
            'xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" '
            f'xmlns:roz="{NS}"><soapenv:Body><roz:StatusNespolehlivySubjektRozsirenyV2Request>{body}'
            '</roz:StatusNespolehlivySubjektRozsirenyV2Request></soapenv:Body></soapenv:Envelope>').encode()


def post(payload, url=URL):
    """At most one request per second. A dropped connection is tried once more; an HTTP error is not."""
    request = Request(url, payload, {'Content-Type': 'text/xml; charset=utf-8', 'SOAPAction': f'"{ACTION}"',
                                     'User-Agent': 'supplier-check/0.1'})
    for attempt in (1, 2):
        time.sleep(max(0, _last[0] + 1 - time.monotonic()))
        _last[0] = time.monotonic()
        try:
            with urlopen(request, timeout=30) as response:
                return response.read()
        except HTTPError:
            raise
        except (OSError, HTTPException):
            if attempt == 2:
                raise


def fetch_ares(ico):
    """(record, None) or (None, reason). A failed ARES is reported, never ignored."""
    try:
        with urlopen(Request(ARES_URL + ico, headers={'User-Agent': 'supplier-check/0.1'}), timeout=15) as response:
            return json.load(response), None
    except HTTPError as failure:
        return None, f'HTTP {failure.code}'
    except Exception as failure:
        return None, type(failure).__name__


def tag(e):
    return e.tag.split('}')[-1]


def parse(xml):
    """{dic: subject} from the service answer. Raises ValueError when the service reports an error."""
    root = ET.fromstring(xml)
    status = next((e for e in root.iter() if tag(e) == 'status'), None)
    if status is None or status.get('statusCode') != '0':
        raise ValueError('service status: ' + (status.get('statusText', '?') if status is not None else 'no status'))
    result = {}
    for s in root.iter():
        if tag(s) != 'statusSubjektu':
            continue
        accounts = []
        for a in s.iter():
            if tag(a) == 'standardniUcet':
                accounts.append(dict(prefix=a.get('predcisli', ''), number=a.get('cislo', ''), bank=a.get('kodBanky', '')))
            elif tag(a) == 'nestandardniUcet':
                accounts.append(dict(other=a.get('cislo', '')))
        name = next((e.text for e in s if tag(e) == 'nazevSubjektu'), None)
        result[s.get('dic')] = dict(unreliable=s.get('nespolehlivyPlatce'), type=s.get('typSubjektu'),
                                    since=s.get('datumZverejneniNespolehlivosti'),
                                    name=(name or '').strip() or None, accounts=accounts)
    return result


def account_key(text):
    """(prefix, number, bank) from 'prefix-number/bank', 'number/bank' or a Czech IBAN."""
    t = re.sub(r'\s', '', text).upper()
    m = re.fullmatch(r'CZ\d{2}(\d{4})(\d{6})(\d{10})', t)
    if m:
        bank, prefix, number = m.groups()
    else:
        m = re.fullmatch(r'(?:(\d{1,6})-)?(\d{2,10})/(\d{4})', t)
        if not m:
            raise ValueError('account format: prefix-number/bank, number/bank or CZ IBAN')
        prefix, number, bank = m.group(1) or '', m.group(2), m.group(3)
    return prefix.lstrip('0'), number.lstrip('0'), bank


def published(account, accounts):
    key = account_key(account)
    for a in accounts:
        if 'other' in a:
            try:
                if account_key(a['other']) == key:
                    return True
            except ValueError:
                continue
        elif (a['prefix'].lstrip('0'), a['number'].lstrip('0'), a['bank']) == key:
            return True
    return False


def plain(text):
    return unicodedata.normalize('NFKD', text or '').encode('ascii', 'ignore').decode().lower()


def in_liquidation(name):
    """The tax register cuts names at 23 characters, so "... v lik" at the very end counts too."""
    text = plain(name).rstrip()
    return 'v likvidaci' in text or len(name or '') >= 23 and bool(re.search(r' v lik(v(i(d(a(c)?)?)?)?)?$', text))


def not_found(subject):
    return subject['type'] == 'NENALEZEN' or subject['unreliable'] == 'NENALEZEN'


def judge(subject, error, ares=None, account=None, group=None, ares_error=None):
    """(rule, findings). `ares` is the ARES record of the firm as a dict, or None when not supplied.
    `group` is (number, register answer) for the VAT group named in the ARES record, or None."""
    findings = []
    name = (ares or {}).get('obchodniJmeno') or (subject or {}).get('name')
    ceased = bool((ares or {}).get('datumZaniku'))
    liquidation = in_liquidation(name)
    if liquidation:
        findings.append('The firm name says it is in liquidation (' + ('ARES' if ares else 'tax register, shortened name') + ').')
    if ceased:
        findings.append(f"ARES: ceased to exist on {ares['datumZaniku']}.")
    checked = [('', subject)] + ([(f'VAT group CZ{group[0]} ', group[1])] if group else [])
    listed = [(who, s) for who, s in checked
              if s and (s['unreliable'] == 'ANO' or s['type'] == 'NESPOLEHLIVA_OSOBA')]
    for who, s in listed:
        findings.append(f'Tax administration: {who}published as unreliable' + (f" since {s['since']}." if s['since'] else '.'))
    if listed:
        return 'S2', findings
    if liquidation or ceased:
        return 'S2', findings
    if ares_error:
        findings.append(f'ARES: not checked ({ares_error}). A failed source is not "no risk".')
        return 'S1', findings
    insolvent = ((ares or {}).get('seznamRegistraci') or {}).get('stavZdrojeIr') == 'AKTIVNI'
    if insolvent:
        findings.append('ARES shows an insolvency-register record. Check it in ISIR.')
    if subject is None or group and group[1] is None:
        findings.append('VAT register: not checked (' + (error or 'no answer') + '). A failed source is not "no risk".')
        return 'S1', findings
    registrations = (ares or {}).get('seznamRegistraci') or {}
    member = bool(group) and registrations.get('stavZdrojeSkDph') == 'AKTIVNI' and not not_found(group[1])
    accounts = [] if not_found(subject) else list(subject['accounts'])
    if member:
        accounts += group[1]['accounts']
        findings.append(f'Note: member of VAT group CZ{group[0]} (ARES). The group is not listed as unreliable. '
                        'Membership is not a warning.')
        own = 'own number not registered separately' if not_found(subject) else 'own number not listed as unreliable'
        findings.append(f'VAT register: {own}, {len(accounts)} published account(s) including the group.')
    elif not_found(subject):
        findings.append('VAT register: number not found. A member of a VAT group has a different tax number.')
        return ('S3' if ares and not insolvent else 'S1'), findings
    else:
        findings.append(f"VAT register: {subject['type']}, not listed as unreliable, {len(accounts)} published account(s).")
    if account:
        if published(account, accounts):
            findings.append('The account to be paid is among the published accounts.')
        else:
            findings.append('The account to be paid is NOT among the published accounts.')
            return ('S1' if insolvent else 'S3'), findings
    return ('S1' if insolvent else 'S4'), findings


def connect(path=None):
    path = Path(path or ROOT / 'data' / 'supplier.sqlite')
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.execute('PRAGMA journal_mode=TRUNCATE')
    db.executescript('''
      CREATE TABLE IF NOT EXISTS checks(key PRIMARY KEY, ico, checked_at, rule, rules_version, account_checked);
      CREATE TABLE IF NOT EXISTS answers(key, source, ok, body, PRIMARY KEY(key, source));
      CREATE TABLE IF NOT EXISTS findings(key, n, text, PRIMARY KEY(key, n));''')
    return db


def save(db, ico, checked_at, rule, findings, account, answers):
    """A repeated check of the same firm, day, account and rules replaces the row: no duplicates."""
    account_hash = hashlib.sha256('-'.join(account_key(account)).encode()).hexdigest()[:12] if account else ''
    key = f'{ico}|{checked_at[:10]}|{account_hash}|{RULES_VERSION}'
    with db:
        db.execute('INSERT OR REPLACE INTO checks VALUES(?,?,?,?,?,?)',
                   (key, ico, checked_at, rule, RULES_VERSION, int(bool(account))))
        db.execute('DELETE FROM findings WHERE key=?', (key,))
        db.executemany('INSERT INTO findings VALUES(?,?,?)', [(key, i, t) for i, t in enumerate(findings)])
        for source, ok, body in answers:
            db.execute('INSERT OR REPLACE INTO answers VALUES(?,?,?,?)', (key, source, int(ok), body))
    return key


LABEL = dict(S1='cannot be checked. Send to the buyer.', S2='stop. Send to the head of purchasing.',
             S3='risk flag present. Send to the buyer.', S4='no flags found.')


def card(ico, name, checked, rule, findings, ares_given):
    missing = ([] if ares_given else ['ARES company register']) + NOT_CHECKED
    until = (datetime.fromisoformat(checked) + timedelta(days=30)).date()
    return '\n'.join([f'SUPPLIER RISK CARD: {name or "ICO " + ico}', f'ICO {ico}. Checked {checked} (UTC).',
                      f'RESULT BY RULES (computed by code): {rule}: {LABEL[rule]}', ''] + findings + [
                      '', 'Not checked: ' + ', '.join(missing) + '.',
                      f'VAT status and accounts change: check again before each payment. Card too old after {until}.',
                      'Not the policy of any company and not an approval. A person decides.']) + '\n'


def check(ico, account=None, ares=None, db=None, send=post, out=None, ares_error=None):
    if not re.fullmatch(r'\d{8}', ico):
        raise ValueError('ICO must be 8 digits')
    if account:
        account_key(account)
    checked = now().isoformat()
    subject, group_subject, error, raw = None, None, None, ''
    dic, group_dic = ico, None
    if ares and str(ares.get('dic', '')).upper().startswith('CZ'):
        dic = ares['dic'][2:]
    if ares and str(ares.get('dicSkDph', '')).upper().startswith('CZ'):
        group_dic = ares['dicSkDph'][2:]
    try:
        raw = send(envelope([dic] + ([group_dic] if group_dic else []))).decode('utf-8', 'replace')
        answered = parse(raw)
        subject, group_subject = answered.get(dic), answered.get(group_dic)
        if subject is None or group_dic and group_subject is None:
            error = 'number missing in the answer'
    except Exception as failure:  # any failure of the source means "not checked"
        error = type(failure).__name__
    group = (group_dic, group_subject) if group_dic else None
    rule, findings = judge(subject, error, ares, account, group, ares_error)
    if not valid_ico(ico):
        findings.append('Note: the check digit of this company number does not match.')
    answers = [('vat_register', subject is not None, json.dumps(subject) if subject else json.dumps(dict(error=error)))]
    if group_subject:
        answers.append(('vat_group', True, json.dumps(group_subject)))
    if ares:
        keep = {k: ares.get(k) for k in ('ico', 'obchodniJmeno', 'dic', 'dicSkDph', 'datumVzniku', 'datumZaniku', 'pravniForma')}
        answers.append(('ares', True, json.dumps(keep)))
    close = db is None
    db = db or connect()
    save(db, ico, checked, rule, findings, account, answers)
    if close:
        db.close()
    name = (ares or {}).get('obchodniJmeno') or (subject or {}).get('name')
    folder = Path(out or ROOT / 'cards')
    folder.mkdir(exist_ok=True)
    text = card(ico, name, checked, rule, findings, bool(ares))
    (folder / f'{ico}.txt').write_text(text)
    body = dict(ico=ico, name=name, checked_at=checked, rule=rule, findings=findings,
                rules_version=RULES_VERSION, ares=bool(ares))
    (folder / f'{ico}.json').write_text(json.dumps(body, indent=1, ensure_ascii=False))
    return rule, findings, text


def main(argv=None):
    ap = argparse.ArgumentParser(description='Czech supplier check (VAT register, rules S1-S4)')
    ap.add_argument('command', choices=['check', 'test-icos', 'rules'])
    ap.add_argument('ico', nargs='?')
    ap.add_argument('--account', help='account to be paid: prefix-number/bank or CZ IBAN')
    ap.add_argument('--ares', type=Path, help='file with the ARES record (JSON); without it ARES is asked live')
    a = ap.parse_args(argv)
    if a.command == 'rules':
        print(RULES)
        return
    if a.command == 'test-icos':
        for ico in ('45274649', '25083325', '99999999'):
            record, failed = fetch_ares(ico)
            rule, findings, _ = check(ico, ares=record, ares_error=failed)
            print(ico, rule, LABEL[rule], '|', ' '.join(findings))
        return
    if not a.ico:
        ap.error('give an ICO')
    record, failed = None, None
    if a.ares:
        record = json.loads(a.ares.read_text())
    elif re.fullmatch(r'\d{8}', a.ico):
        record, failed = fetch_ares(a.ico)
    print(check(a.ico, a.account, record, ares_error=failed)[2])


if __name__ == '__main__':
    main()
