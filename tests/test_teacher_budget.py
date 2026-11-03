import tempfile
from pathlib import Path
import unittest
from unittest.mock import Mock
from raed_agritrust.teacher_budget import RequestLedger, BudgetError, TransportFailure, run_attempt

class BudgetTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'ledger.sqlite'
        self.db=RequestLedger(self.path,currency='CNY',max_micro=100,max_requests=3)
        self.rights={p:{'eligible':True} for p in ('train','distill','external_teacher')}
    def tearDown(self):self.db.close();self.tmp.cleanup()
    def call(self,transport,**kwargs):
        args=dict(request_id='a',payload={'text':'synthetic fixture'},provider='ark',model='fixture',rate_version='fixture-r1',max_cost_micro=60,gate_open=True,rights=self.rights,transport=transport)
        args.update(kwargs);return run_attempt(self.db,**args)
    def test_resume_success_is_cached_not_rebilled(self):
        t=Mock(return_value=dict(actual_micro=30,usage={'input_tokens':5},result={'answer':'fixture'}))
        a=self.call(t);self.db.close();self.db=RequestLedger(self.path,currency='CNY',max_micro=100,max_requests=3)
        self.assertEqual(self.call(t),a);self.assertEqual(t.call_count,1);self.assertEqual(self.db.summary()['committed_micro'],30)
        with self.assertRaises(BudgetError):self.call(t,payload={'text':'changed'})
        self.assertEqual(t.call_count,1)
    def test_timeout_is_charged_conservatively_and_not_replayed(self):
        t=Mock(side_effect=TransportFailure('timeout'))
        with self.assertRaises(TransportFailure):self.call(t)
        self.assertEqual(self.db.summary()['committed_micro'],60)
        with self.assertRaises(BudgetError):self.call(t)
        with self.assertRaises(BudgetError):self.call(t,request_id='b',provider='deepseek')
        self.assertEqual(t.call_count,1)
    def test_gate_and_unknown_rights_call_no_transport(self):
        t=Mock()
        for kwargs in ({'gate_open':False},{'rights':{}},{'rights':{'train':{'eligible':True}}}):
            with self.assertRaises(BudgetError):self.call(t,**kwargs)
        t.assert_not_called();self.assertEqual(self.db.summary()['requests'],0)
    def test_crash_reservation_survives_and_policy_is_immutable(self):
        self.db.reserve('a','hash','ark','model',60)
        self.db.close();self.db=RequestLedger(self.path,currency='CNY',max_micro=100,max_requests=3)
        with self.assertRaises(BudgetError):self.db.reserve('a','hash','ark','model',60)
        with self.assertRaises(BudgetError):RequestLedger(self.path,currency='CNY',max_micro=200,max_requests=3)
    def test_actual_overrun_is_recorded_not_hidden(self):
        t=Mock(return_value=dict(actual_micro=120,usage={'tokens':1},result='fixture'))
        self.call(t);self.assertTrue(self.db.summary()['budget_exceeded']);self.assertEqual(self.db.summary()['committed_micro'],120)
        with self.assertRaises(BudgetError):self.call(t,request_id='b')
    def test_two_workers_cannot_spend_same_budget(self):
        other=RequestLedger(self.path,currency='CNY',max_micro=100,max_requests=3)
        try:
            self.db.reserve('a','hash','ark','model',60)
            with self.assertRaises(BudgetError):other.reserve('b','hash','deepseek','model',60)
        finally:other.close()
    def test_negative_boolean_or_float_costs_fail_closed(self):
        for cost in (-1,True,0.5):
            with self.assertRaises(BudgetError):self.db.reserve('x','hash','ark','model',cost)
    def test_missing_usage_stays_uncertain(self):
        with self.assertRaises(KeyError):self.call(Mock(return_value={'result':'fixture'}))
        self.assertEqual(self.db.summary()['states'],{'uncertain':1})
