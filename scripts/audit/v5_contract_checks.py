"""Validate proposed JSON contracts in an isolated audit dependency environment."""
import copy
import json
import unittest

from jsonschema import Draft202012Validator, FormatChecker
from v5_policy_prototype import decide
from v5_reports import OUT

ID = '00000000-0000-4000-8000-000000000001'
NOW = '2026-11-07T12:00:00Z'
PAYLOADS = {
    'lead_received': {'source_record_id':'row1','consent_provenance_ref':'consent1'},
    'lead_assigned': {'assigned_agent_id':ID,'assignment_reason':'reviewed'},
    'first_contact_attempted': {'action_id':ID,'channel':'WHATSAPP','approval_id':ID},
    'first_contact_confirmed': {'provider_message_id':'provider1','delivered_at':NOW,'provider_account_id':'account1'},
    'buyer_qualified': {'requirements_version':1,'confirmation_status':'BUYER_CONFIRMED','unknown_fields':[]},
    'valid_property_matched': {'property_id':ID,'requirements_version':1,'inventory_version':1,'fx_ref':'rate1'},
    'visit_booked': {'visit_id':ID,'slot_id':ID,'property_id':ID,'hold_version':1},
    'visit_confirmed': {'visit_id':ID,'buyer_confirmation_ref':'confirm1','slot_version':1},
    'visit_attended': {'visit_id':ID,'attendance_ref':'evidence1','evidence_tier':'INDEPENDENT','verification_actor':ID},
    'visit_no_show': {'visit_id':ID,'evidence_ref':'evidence1','observation_cutoff':NOW},
    'offer_sent': {'offer_id':ID,'approval_id':ID,'receipt_ref':'receipt1'},
    'booking_verified': {'booking_id':ID,'verification_ref':'evidence1','amount_minor':10000,'currency':'INR'},
    'brokerage_due': {'commission_id':ID,'contract_ref':'contract1','amount_minor':10000,'currency':'INR'},
    'brokerage_received': {'commission_id':ID,'cash_receipt_ref':'cash1','amount_minor':10000,'currency':'INR','reconciliation_status':'MATCHED'},
    'lead_lost': {'reason_code':'BUYER_DECLINED','evidence_ref':'evidence1'},
    'lead_reactivated': {'prior_lost_event_id':ID,'current_consent_ref':'consent1','reactivation_reason':'BUYER_REQUEST'},
    'opt_out_recorded': {'channel_scope':'ALL','purpose_scope':'ALL','request_ref':'reply1','effective_at':NOW},
    'human_override': {'action_id':ID,'original_decision_ref':'decision1','override_reason':'corrected fact','actor_role':'MANAGER'},
    'provider_accepted': {'action_id':ID,'provider_account_id':'account1','provider_message_id':'provider1','accepted_at':NOW},
    'human_reply_received': {'conversation_id':ID,'message_id':'inbound1','received_at':NOW,'identity_verification':'UNVERIFIED'},
    'cash_refunded': {'commission_id':ID,'cash_receipt_ref':'refund1','amount_minor':100,'currency':'INR'},
}


def event(name):
    return {'schema_version': '1.0', 'event_id': ID, 'organization_id': ID, 'person_id': ID,
                'event_type': name, 'actor_id': ID, 'actor_type': 'HUMAN', 'occurred_at': NOW, 'ingested_at': NOW,
                'source': 'SYNTHETIC', 'source_record_id': 'row1', 'evidence_tier': 'INDEPENDENT',
                'evidence_ref': 'fixture1', 'idempotency_key': 'fixture-action1', 'synthetic': True,
                'payload': copy.deepcopy(PAYLOADS[name])}


class EventContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        schema=json.loads((OUT/'workflow_event.schema.json').read_text(encoding='utf-8'))
        Draft202012Validator.check_schema(schema)
        cls.validator=Draft202012Validator(schema, format_checker=FormatChecker())

    def test_all_twenty_one_named_contracts_accept_typed_fixture(self):
        self.assertEqual(len(PAYLOADS),21)
        for name in PAYLOADS:
            with self.subTest(name=name):
                self.validator.validate(event(name))

    def test_each_variant_rejects_missing_required_field(self):
        for name in PAYLOADS:
            value=event(name)
            value['payload'].pop(next(iter(value['payload'])))
            with self.subTest(name=name):
                self.assertFalse(self.validator.is_valid(value))

    def test_rejects_cross_event_and_unrecognized_payloads(self):
        value=event('provider_accepted');value['event_type']='visit_attended'
        self.assertFalse(self.validator.is_valid(value))
        value=event('visit_attended');value['payload']['invented_revenue']=999999
        self.assertFalse(self.validator.is_valid(value))
        value=event('visit_attended');value['other_tenant_data']={}
        self.assertFalse(self.validator.is_valid(value))

    def test_formats_version_and_money_are_typed(self):
        for field,bad in [('event_id','not-uuid'),('occurred_at','yesterday'),('schema_version','99'),('synthetic','true')]:
            value=event('brokerage_received');value[field]=bad
            with self.subTest(field=field):
                self.assertFalse(self.validator.is_valid(value))
        for amount in [-1,1.25,'100']:
            value=event('brokerage_received');value['payload']['amount_minor']=amount
            self.assertFalse(self.validator.is_valid(value))
        value=event('brokerage_received');value['payload']['currency']='₹'
        self.assertFalse(self.validator.is_valid(value))

    def test_schema_is_not_currency_or_tenant_authority(self):
        # Deliberately documents the structural boundary: runtime checks still required.
        value=event('brokerage_received');value['payload']['currency']='XYZ'
        self.assertTrue(self.validator.is_valid(value))
        value['organization_id']='00000000-0000-4000-8000-000000000002'
        self.assertTrue(self.validator.is_valid(value))


class PolicyPrototype(unittest.TestCase):
    def setUp(self):
        self.policy={'jurisdictions':{'ZZ':{'counsel_signed_off':True,'effective_from':'2026-01-01','effective_until':'2026-12-31',
                     'allowed_actions':['DRAFT_SEND'],'channels':{'WHATSAPP':'APPROVED'},'required_evidence':['consent','inventory_fresh']}}}
        self.evidence={'tenant_authorized': True,'not_revoked': True,'consent': True,'inventory_fresh': True}

    def call(self,**kwargs):
        return decide(self.policy,'ZZ','WHATSAPP','DRAFT_SEND',self.evidence,today='2026-11-07',**kwargs)

    def test_no_send_default_and_explicit_synthetic_allow(self):
        self.assertEqual(self.call(),(False,'NO_SEND'))
        self.assertTrue(self.call(no_send=False)[0])

    def test_each_unknown_or_denied_evidence_blocks(self):
        for key in self.evidence:
            for bad in (False,None,'true'):
                evidence=dict(self.evidence);evidence[key]=bad
                self.assertFalse(decide(self.policy,'ZZ','WHATSAPP','DRAFT_SEND',evidence,today='2026-11-07',no_send=False)[0])

    def test_unknown_market_channel_dates_and_approval_block(self):
        self.assertFalse(decide(self.policy,'AA','WHATSAPP','DRAFT_SEND',self.evidence,today='2026-11-07',no_send=False)[0])
        self.policy['jurisdictions']['ZZ']['effective_until']='2026-10-01'
        self.assertFalse(self.call(no_send=False)[0])
        self.policy['jurisdictions']['ZZ']['effective_until']=None
        self.assertFalse(self.call(no_send=False)[0])
        self.policy['jurisdictions']['ZZ']['counsel_signed_off']=False
        self.assertFalse(self.call(no_send=False)[0])

    def test_all_research_country_configs_deny(self):
        cfg=json.loads((OUT/'jurisdiction_policy_proposed.json').read_text(encoding='utf-8'))
        for country in cfg['jurisdictions']:
            self.assertFalse(decide(cfg,country,'WHATSAPP','DRAFT_SEND',self.evidence,today='2026-11-07',no_send=False)[0])


if __name__=='__main__':
    suite=unittest.defaultTestLoader.loadTestsFromModule(__import__(__name__))
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    (OUT/'contract_checks_result.json').write_text(json.dumps({'scope':'PROPOSED CONTRACTS/RESEARCH PROTOTYPE ONLY; not application or provider protection',
        'tests_run':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),'successful':result.wasSuccessful(),
        'named_event_variants':21,'live_model_or_provider_calls':0},indent=2),encoding='utf-8')
    raise SystemExit(0 if result.wasSuccessful() else 1)
