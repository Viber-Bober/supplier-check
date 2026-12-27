import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree.ElementTree import ParseError

import vat_list as vat


def fixture(body, op=vat.LIST, code='0'):
    return (f'<Envelope xmlns="{vat.SOAP[1:-1]}" xmlns:r="{vat.NS}"><Body><r:{op}Response>'
            f'<r:status statusCode="{code}"/>{body}'
            f'</r:{op}Response></Body></Envelope>').encode()


class VatTest(unittest.TestCase):
    def test_list(self):
        xml = fixture('<r:platce dic="CZ00000001"/><r:dic> 00000001 </r:dic>'
                      '<r:dic>888888888</r:dic><r:dic>9999999999</r:dic>'
                      '<r:nespolehlivyPlatce><r:dic>699000000</r:dic></r:nespolehlivyPlatce>')
        with patch.object(vat, 'request', return_value=xml):
            data = vat.snapshot()
        self.assertEqual(data['dic'], ['00000001', '699000000'])
        self.assertEqual(data['count'], 2)
        self.assertNotIn('partial', data)

    def test_invalid_preserves_file(self):
        with tempfile.TemporaryDirectory(dir=vat.ROOT) as folder:
            target = Path(folder) / 'snapshot.json'
            target.write_text('previous')
            good = '<r:platce dic="00000001"/>'
            for xml in (fixture(good).replace(b'<r:status statusCode="0"/>', b''),
                        fixture(good + '<r:other dic="00000002"/>'),
                        fixture(good + '<r:platce/>'),
                        fixture(good + '<r:platce dic="00000002"><r:bad/></r:platce>'),
                        b'', b'<html/>', fixture(''), fixture('<r:dic>00000003</r:dic><r:dic>bad</r:dic>'),
                        fixture('<r:platce/>'), fixture('<r:dic>00000003</r:dic>', code='')):
                with patch.object(vat, 'OUTPUT', target), patch.object(vat, 'request', return_value=xml):
                    with self.assertRaises((ParseError, ValueError)):
                        vat.main()
                self.assertEqual(target.read_text(), 'previous')

    def test_partial(self):
        numbers = ['00000001', '00000002', '99999999', '888888888', '9999999999']
        status = fixture('<r:statusPlatceDPH dic="00000001" nespolehlivyPlatce="NE"/>'
                         '<r:statusPlatceDPH dic="00000002" nespolehlivyPlatce="NENALEZEN"/>'
                         '<r:statusPlatceDPH dic="888888888" nespolehlivyPlatce="ANO"/>'
                         '<r:statusPlatceDPH dic="9999999999" nespolehlivyPlatce="NENALEZEN"/>', vat.STATUS)
        for rejected in (f'<Envelope xmlns="{vat.SOAP[1:-1]}"><Body><Fault/></Body></Envelope>'.encode(), fixture('', code='1')):
            with patch.object(vat, 'tracked', return_value=numbers), patch.object(
                    vat, 'request', side_effect=[rejected, status]):
                data = vat.snapshot()
            self.assertTrue(data['partial'])
            self.assertEqual(data['covered'], numbers[:2])
            self.assertEqual(data['unregistered'], numbers[1:2])
            self.assertEqual(data['count'], 0)

    def test_tracked_includes_vat_group(self):
        record = b'{"dic": "CZ00000001", "dicSkDph": "CZ699000001"}'
        with patch.object(vat, 'urlopen', side_effect=lambda *a, **k: io.BytesIO(record)):
            self.assertEqual(vat.tracked(), ['00000001', '699000001'])

    def test_bad_status(self):
        for flag in ('', 'UNKNOWN'):
            with self.assertRaises(ValueError):
                vat.parse(fixture(f'<r:statusPlatceDPH dic="00000001" nespolehlivyPlatce="{flag}"/>',
                                  vat.STATUS), ['00000001'])

    def test_request(self):
        for op, numbers in [(vat.LIST, []), (vat.STATUS, ['CZ00000001'])]:
            with patch.object(vat, 'urlopen') as send:
                vat.request(op, numbers)
            req = send.call_args.args[0]
            self.assertEqual(req.get_header('Soapaction'), 'get' + op)
            root = vat.ET.fromstring(req.data)
            body = root.find(vat.SOAP + 'Body')
            self.assertEqual(body[0].tag, vat.SERVICE + op + 'Request')
            self.assertEqual([(e.tag, e.text) for e in body[0]],
                             [(vat.SERVICE + 'dic', n[2:]) for n in numbers])

    def test_page_policy(self):
        html = (vat.ROOT / 'index.html').read_text()
        policy = html.split('http-equiv="Content-Security-Policy" content="')[1].split('"')[0]
        directives = {key: set(values) for key, *values in
                      (part.split() for part in policy.split(';') if part.strip())}
        self.assertEqual(directives['default-src'], {"'none'"})
        self.assertEqual(directives['script-src'], {"'self'", "'unsafe-inline'"})
        self.assertEqual(directives['style-src'], {"'unsafe-inline'"})
        self.assertEqual(directives['connect-src'],
                         {"'self'", 'https://ares.gov.cz', 'https://raw.githubusercontent.com'})
        self.assertLess(html.index(policy), html.index('<script src="vat.js?v=2">'))

    def test_unrelated_fault_does_not_trigger_fallback(self):
        with self.assertRaises(ValueError) as caught:
            vat.soap_answer(b'<html><Fault/></html>')
        self.assertNotIsInstance(caught.exception, vat.Rejected)

    def test_mixed_status_rows_fail(self):
        good = '<r:statusPlatceDPH dic="00000001" nespolehlivyPlatce="NE"/>'
        for bad in ('<r:unknown/>', '<r:statusPlatceDPH dic="00000002"/>',
                    '<r:statusPlatceDPH dic="00000001" nespolehlivyPlatce="ANO"/>'):
            with self.assertRaises(ValueError):
                vat.parse(fixture(good + bad, vat.STATUS), ['00000001', '00000002'])
