"""Offline tests: the answers of the tax service are invented. No network."""
import json
import tempfile
import unittest
from pathlib import Path

import supplier

NS = supplier.NS


def answer(*subjects, code='0'):
    body = ''
    for dic, unreliable, kind, name in subjects:
        accounts = ('<zverejneneUcty><ucet><standardniUcet predcisli="19" cislo="0000123456" kodBanky="0100"/></ucet>'
                    '<ucet><nestandardniUcet cislo="CZ0008000000190000000001"/></ucet></zverejneneUcty>'
                    if kind in ('PLATCE_DPH', 'SKUPINA_DPH') else '')
        label = f'<nazevSubjektu>{name}</nazevSubjektu>' if name else ''
        body += (f'<statusSubjektu dic="{dic}" nespolehlivyPlatce="{unreliable}" typSubjektu="{kind}">'
                 f'{accounts}{label}</statusSubjektu>')
    return (f'<Envelope><Body><StatusNespolehlivySubjektRozsirenyResponse xmlns="{NS}">'
            f'<status statusCode="{code}" statusText="X"/>{body}'
            '</StatusNespolehlivySubjektRozsirenyResponse></Body></Envelope>').encode()


def offline(_):
    raise OSError('network is off')


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = supplier.connect(Path(self.tmp.name) / 's.sqlite')
        self.addCleanup(self.db.close)

    def run_check(self, ico, reply, **kw):
        send = reply if callable(reply) else (lambda _: reply)
        return supplier.check(ico, db=self.db, send=send, out=self.tmp.name, **kw)


class Rules(Base):
    def test_clean_firm_is_s4(self):
        rule, _, text = self.run_check('00000001', answer(('00000001', 'NE', 'PLATCE_DPH', 'Test a.s.')))
        self.assertEqual(rule, 'S4')
        self.assertIn('no flags found', text)
        self.assertIn('Not checked', text)
        self.assertNotIn('reliable to sign', text)

    def test_unreliable_is_s2(self):
        self.assertEqual(self.run_check('00000001', answer(('00000001', 'ANO', 'PLATCE_DPH', 'Test a.s.')))[0], 'S2')

    def test_liquidation_is_s2(self):
        reply = answer(('00000002', 'NE', 'PLATCE_DPH', 'Test CZ, a.s. v likvidaci'))
        self.assertEqual(self.run_check('00000002', reply)[0], 'S2')

    def test_shortened_name_of_a_liquidated_firm(self):
        self.assertTrue(supplier.in_liquidation('TESTBANK CZ, A.S. V LIK'))
        self.assertTrue(supplier.in_liquidation('Test a.s. v likvidaci'))
        self.assertFalse(supplier.in_liquidation('Novak v Likov'))
        self.assertFalse(supplier.in_liquidation('TEST, A. S.             '))

    def test_unknown_number(self):
        reply = answer(('99999999', 'NENALEZEN', 'NENALEZEN', None))
        rule, findings, _ = self.run_check('99999999', reply)
        self.assertEqual(rule, 'S1')
        self.assertIn('check digit', ' '.join(findings))
        ares = dict(ico='99999999', obchodniJmeno='Known s.r.o.')
        self.assertEqual(self.run_check('99999999', reply, ares=ares)[0], 'S3')

    def test_vat_group_member(self):
        ares = dict(dic='CZ00000001', dicSkDph='CZ699000001', obchodniJmeno='Member a.s.',
                    seznamRegistraci=dict(stavZdrojeSkDph='AKTIVNI'))
        own = ('00000001', 'NENALEZEN', 'NENALEZEN', None)
        clean = ('699000001', 'NE', 'SKUPINA_DPH', None)
        sent = []
        rule, findings, _ = self.run_check('00000001', lambda x: sent.append(x.decode()) or answer(own, clean),
                                           ares=ares, account='19-123456/0100')
        self.assertEqual(rule, 'S4')
        self.assertIn('CZ699000001', ' '.join(findings))
        self.assertIn('<roz:dic>00000001</roz:dic><roz:dic>699000001</roz:dic>', sent[0])
        listed = ('699000001', 'ANO', 'SKUPINA_DPH', None)
        self.assertEqual(self.run_check('00000001', answer(own, listed), ares=ares)[0], 'S2')
        own_listed = ('00000001', 'ANO', 'PLATCE_DPH', None)
        self.assertEqual(self.run_check('00000001', answer(own_listed, clean), ares=ares)[0], 'S2')
        self.assertEqual(self.run_check('00000001', answer(own), ares=ares)[0], 'S1')
        ended = dict(ares, seznamRegistraci=dict(stavZdrojeSkDph='ZANIKLY'))
        self.assertEqual(self.run_check('00000001', answer(own, clean), ares=ended)[0], 'S3')

    def test_insolvency_record_and_ares_failure_are_s1(self):
        clean = answer(('00000001', 'NE', 'PLATCE_DPH', 'Test a.s.'))
        ares = dict(dic='CZ00000001', obchodniJmeno='Test a.s.', seznamRegistraci=dict(stavZdrojeIr='AKTIVNI'))
        rule, findings, _ = self.run_check('00000001', clean, ares=ares)
        self.assertEqual(rule, 'S1')
        self.assertIn('ISIR', ' '.join(findings))
        listed = answer(('00000001', 'ANO', 'PLATCE_DPH', 'Test a.s.'))
        self.assertEqual(self.run_check('00000001', listed, ares=ares)[0], 'S2')
        self.assertEqual(self.run_check('00000001', clean, ares_error='HTTP 500')[0], 'S1')
        self.assertEqual(self.run_check('00000001', listed, ares_error='HTTP 500')[0], 'S2')

    def test_source_down_is_s1(self):
        rule, findings, _ = self.run_check('00000001', offline)
        self.assertEqual(rule, 'S1')
        self.assertIn('not checked', ' '.join(findings))

    def test_service_error_is_s1(self):
        self.assertEqual(self.run_check('00000001', answer(code='3'))[0], 'S1')

    def test_account_published_or_not(self):
        reply = answer(('00000001', 'NE', 'PLATCE_DPH', 'Test a.s.'))
        self.assertEqual(self.run_check('00000001', reply, account='19-123456/0100')[0], 'S4')
        self.assertEqual(self.run_check('00000001', reply, account='000019-0000123456/0100')[0], 'S4')
        self.assertEqual(self.run_check('00000001', reply, account='CZ00 0800 0000 1900 0000 0001')[0], 'S4')
        self.assertEqual(self.run_check('00000001', reply, account='19-0000000001/0800')[0], 'S4')
        self.assertEqual(self.run_check('00000001', reply, account='19-123456/0800')[0], 'S3')

    def test_repeat_makes_no_duplicate(self):
        reply = answer(('00000001', 'NE', 'PLATCE_DPH', 'Test a.s.'))
        self.run_check('00000001', reply)
        self.run_check('00000001', reply)
        self.assertEqual(self.db.execute('SELECT count(*) FROM checks').fetchone()[0], 1)

    def test_bad_input(self):
        for bad in ('123', 'CZ00000001', '00000001; drop'):
            with self.assertRaises(ValueError):
                self.run_check(bad, offline)
        with self.assertRaises(ValueError):
            self.run_check('00000001', offline, account='not an account')

    def test_request_carries_only_the_number(self):
        xml = supplier.envelope(['00000001']).decode()
        self.assertIn('<roz:dic>00000001</roz:dic>', xml)


if __name__ == '__main__':
    unittest.main()
