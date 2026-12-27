"""Refresh the static VAT snapshot. Run from any directory."""
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from supplier import NS, ROOT, URL

OUTPUT = ROOT / 'data/unreliable_vat.json'
ARES = 'https://ares.gov.cz/ekonomicke-subjekty-v-be/rest/ekonomicke-subjekty/'
LIST = 'SeznamNespolehlivyPlatce'
STATUS = 'StatusNespolehlivyPlatce'


class Rejected(ValueError):
    """The service explicitly rejected the operation."""


def normalize(value):
    match = re.fullmatch(r'(?:CZ)?([0-9]{8,10})', (value or '').strip(), re.I)
    if not match:
        raise ValueError('Invalid VAT number')
    return match[1]


def request(operation, numbers=()):
    body = ''.join(f'<roz:dic>{normalize(n)}</roz:dic>' for n in numbers)
    xml = ('<?xml version="1.0" encoding="utf-8"?><soapenv:Envelope '
           'xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" '
           f'xmlns:roz="{NS}"><soapenv:Header/><soapenv:Body><roz:{operation}Request>{body}'
           f'</roz:{operation}Request></soapenv:Body></soapenv:Envelope>')
    req = Request(URL, xml.encode(), {'Content-Type': 'text/xml; charset=utf-8',
                                      'SOAPAction': f'get{operation}'})
    try:
        with urlopen(req, timeout=90) as response:
            return response.read()
    except HTTPError as error:
        if error.code in (405, 415, 501):
            raise Rejected('Unsupported operation') from error
        if error.code in (400, 500):
            soap_answer(error.read())
        raise


SOAP = '{http://schemas.xmlsoap.org/soap/envelope/}'
SERVICE = '{' + NS + '}'
STATUS_ROWS = {SERVICE + 'statusPlatceDPH'}
LIST_ROWS = STATUS_ROWS | {SERVICE + name for name in ('platce', 'platceDPH', 'nespolehlivyPlatce')}


def soap_answer(xml):
    root = ET.fromstring(xml)
    body = root.find(SOAP + 'Body')
    if root.tag != SOAP + 'Envelope' or len(root.findall(SOAP + 'Body')) != 1 or len(body) != 1:
        raise ValueError('Unexpected SOAP envelope')
    answer = body[0]
    if answer.tag == SOAP + 'Fault':
        raise Rejected('SOAP fault')
    return answer


def parse(xml, requested=None):
    answer = soap_answer(xml)
    operation = LIST if requested is None else STATUS
    if answer.tag != SERVICE + operation + 'Response':
        raise ValueError('Unexpected response')
    statuses = answer.findall(SERVICE + 'status')
    if len(statuses) != 1 or len(statuses[0]):
        raise ValueError('Expected one service status')
    code = statuses[0].get('statusCode', '')
    if not re.fullmatch('[0-9]+', code):
        raise ValueError('Invalid service status')
    if code != '0':
        raise Rejected('Service status ' + code)

    allowed = LIST_ROWS if requested is None else STATUS_ROWS
    rows = {}
    if (answer.text or '').strip():
        raise ValueError('Unexpected response text')
    for row in answer:
        if (row.tail or '').strip():
            raise ValueError('Unexpected row text')
        if row is statuses[0]:
            continue
        if requested is None and row.tag == SERVICE + 'dic':
            if len(row) or row.attrib:
                raise ValueError('Malformed list entry')
            number, flag = normalize(row.text), 'ANO'
        else:
            if row.tag not in allowed or (row.text or '').strip():
                raise ValueError('Unexpected payer element')
            value = row.get('dic')
            if len(row):
                if (value is not None or len(row) != 1 or row[0].tag != SERVICE + 'dic'
                        or len(row[0]) or row[0].attrib or (row[0].tail or '').strip()):
                    raise ValueError('Malformed payer element')
                value = row[0].text
            number = normalize(value)
            flag = row.get('nespolehlivyPlatce')
            if requested is None:
                if flag not in (None, 'ANO'):
                    raise ValueError('Unexpected list status')
                flag = 'ANO'
            elif number not in requested or flag not in ('ANO', 'NE', 'NENALEZEN'):
                raise ValueError('Unexpected VAT status')
        if rows.setdefault(number, flag) != flag:
            raise ValueError('Conflicting VAT status')
    if not rows:
        raise ValueError('Empty VAT response')
    return rows


def tracked():
    workflow = json.loads((ROOT / 'n8n/daily_check.json').read_text())
    code = next(n['parameters']['jsCode'] for n in workflow['nodes'] if n['name'] == 'Firms')
    icos = json.loads(re.search(r'const icos\s*=\s*(\[.*?\])', code, re.S)[1])
    numbers = set()
    for ico in icos:
        if not re.fullmatch('[0-9]{8}', ico):
            raise ValueError('Invalid ICO')
        with urlopen(ARES + ico, timeout=20) as response:
            record = json.load(response)
        for field in ('dic', 'dicSkDph'):
            if record.get(field):
                numbers.add(normalize(record[field]))
    if not numbers:
        raise ValueError('No tracked VAT numbers')
    return sorted(numbers)


def snapshot():
    partial = False
    try:
        rows = parse(request(LIST))
    except Rejected:
        numbers = tracked()
        rows = parse(request(STATUS, numbers), numbers)
        partial = True
    rows = {n: flag for n, flag in rows.items() if re.fullmatch(r'[0-9]{8}|699[0-9]{6}', n)}
    if not rows:
        raise ValueError('No eligible VAT numbers')
    extra = {}
    if partial:
        extra = dict(partial=True, covered=sorted(rows),
                     unregistered=sorted(n for n in rows if rows[n] == 'NENALEZEN'))
    listed = sorted(n for n in rows if rows[n] == 'ANO')
    return dict(generated_at=datetime.now(timezone.utc).isoformat(timespec='seconds'),
                source=URL, count=len(listed), dic=listed, **extra)


def main():
    data = snapshot()
    OUTPUT.parent.mkdir(exist_ok=True)
    temp = OUTPUT.with_suffix('.tmp')
    temp.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')
    temp.replace(OUTPUT)


if __name__ == '__main__':
    main()
