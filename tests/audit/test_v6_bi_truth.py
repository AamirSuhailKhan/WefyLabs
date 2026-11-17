"""Real JWT/PG BI scope and evidence: buyer budgets are not collected revenue."""
import unittest
import uuid
from datetime import UTC,datetime
from unittest.mock import patch

from sqlalchemy import select
from v6_fixtures import TenantFixture
from app.models.lead import Lead
from app.models.organization import Organization,OrganizationMember
from app.models.ai_foundation_models import AIRequestRecord
from app.models.billing_models import EntitlementReservation
from app.config import settings
from sqlalchemy import func


class BITruthTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown);await self.f.setup()
        self.f.db.add(OrganizationMember(organization_id=self.f.org_a,broker_id=self.f.b,role='agent'))
        for org,actor,score,status,currency,amount in [
            (self.f.org_a,self.f.a,'hot','qualified','INR',10000000),
            (self.f.org_a,self.f.a,'warm','active','USD',200000),
            (self.f.org_a,self.f.b,'cold','pending',None,None),
            (self.f.org_b,self.f.a,'hot','qualified','EUR',99999999),
            (None,self.f.a,'hot','qualified','INR',88888888)]:
            self.f.db.add(Lead(organization_id=org,broker_id=actor,phone='+1999'+uuid.uuid4().hex[:10],
                name='Synthetic BI fixture',score=score,status=status,pipeline_stage='new',
                budget_currency=currency,budget_max=amount))
        await self.f.db.commit()

    async def summary(self):return await self.f.client.get('/api/v1/bi/executive-summary')

    async def count(self,headers=None):
        response=await self.f.client.post('/api/v1/bi/ask-nl-query',headers=headers,
            json={'query':'Show recorded contact counts'})
        self.assertEqual(response.status_code,200,response.text)
        return next(row['count'] for row in response.json()['data_points'] if row['category']=='Total Leads')

    async def test_buyer_budgets_do_not_establish_revenue_cac_roi_or_deal_pipeline(self):
        response=await self.summary();self.assertEqual(response.status_code,200,response.text)
        data=response.json()
        for key in ['revenue_ytd','pipeline_total_value','avg_customer_acquisition_cost','marketing_campaign_roi_pct']:
            with self.subTest(metric=key):self.assertIsNone(data[key])

    async def test_selected_workspace_counts_exclude_foreign_and_personal_rows(self):
        self.assertEqual(await self.count(),3)

    async def test_manager_sees_workspace_contacts_and_agent_only_assigned_contacts(self):
        self.assertEqual(await self.count(),3)
        member=await self.f.db.scalar(select(OrganizationMember).where(
            OrganizationMember.organization_id==self.f.org_a,OrganizationMember.broker_id==self.f.a))
        member.role='agent';await self.f.db.commit()
        self.assertEqual(await self.count(),2)

    async def test_workspace_selection_is_enforced_for_multi_membership(self):
        self.f.db.add(OrganizationMember(organization_id=self.f.org_b,broker_id=self.f.a,role='agent'))
        await self.f.db.commit()
        missing=await self.summary();self.assertEqual(missing.status_code,409,missing.text)
        self.assertEqual(await self.count({'X-WefyLabs-Organization-Id':str(self.f.org_a)}),3)
        self.assertEqual(await self.count({'X-WefyLabs-Organization-Id':str(self.f.org_b)}),1)

    async def test_viewer_and_deleted_workspace_cannot_read_financial_or_count_metadata(self):
        member=await self.f.db.scalar(select(OrganizationMember).where(
            OrganizationMember.organization_id==self.f.org_a,OrganizationMember.broker_id==self.f.a))
        member.role='viewer';await self.f.db.commit()
        denied=await self.summary();self.assertEqual(denied.status_code,403,denied.text)
        member.role='owner';org=await self.f.db.get(Organization,self.f.org_a)
        org.deleted_at=datetime.now(UTC);await self.f.db.commit()
        deleted=await self.summary();self.assertEqual(deleted.status_code,403,deleted.text)

    async def test_recorded_status_snapshot_does_not_claim_ai_causation_or_verified_conversion(self):
        response=await self.summary();self.assertEqual(response.status_code,200,response.text)
        data=response.json()
        self.assertIsNone(data['conversion_rate_overall_pct'])
        self.assertEqual(data['lead_counts']['total'],3)
        self.assertEqual(data['qualification_rate_pct'],33.33)
        self.assertEqual(data['statistics_basis'],'CURRENT_RECORDED_CRM_STATUS')
        for row in data['anomalies']:
            self.assertIsNone(row['root_cause'])
            self.assertNotIn('without immediate agent call',row['description'])

    async def test_natural_language_input_is_bounded_and_cannot_accept_hidden_options(self):
        for body in [{'query':''},{'query':'x'*1001},{'query':'Synthetic','run_ai':True}]:
            with self.subTest(body=body):
                response=await self.f.client.post('/api/v1/bi/ask-nl-query',json=body)
                self.assertEqual(response.status_code,422,response.text)

    async def test_empty_workspace_has_known_zero_contacts_and_unknown_financials(self):
        leads=(await self.f.db.execute(select(Lead).where(Lead.organization_id==self.f.org_a))).scalars().all()
        for lead in leads:lead.deleted_at=datetime.now(UTC)
        await self.f.db.commit()
        response=await self.summary();self.assertEqual(response.status_code,200,response.text)
        data=response.json()
        self.assertEqual(data['lead_counts']['total'],0)
        self.assertIsNone(data['qualification_rate_pct']);self.assertIsNone(data['revenue_ytd'])
        self.assertEqual(data['anomalies'],[])
        self.assertEqual(response.headers.get('cache-control'),'no-store')

    async def test_unselected_foreign_workspace_is_denied_without_counts(self):
        response=await self.f.client.get('/api/v1/bi/executive-summary',
            headers={'X-WefyLabs-Organization-Id':str(self.f.org_b)})
        self.assertEqual(response.status_code,403,response.text)
        self.assertNotIn('lead_counts',response.json())

    async def test_nl_status_is_explicit_and_never_reserves_or_traces_a_model(self):
        before=[]
        for model in [AIRequestRecord,EntitlementReservation]:
            before.append(await self.f.db.scalar(select(func.count()).select_from(model).where(model.organization_id==self.f.org_a)))
        with patch.dict(settings.__dict__,{'AI_EXTERNAL_GENERATION_ENABLED':True,
                'LIVE_EXTERNAL_ACTIONS_ENABLED':True,'GEMINI_API_KEY':'synthetic-offline-key'}):
            response=await self.f.client.post('/api/v1/bi/ask-nl-query',json={'query':'Forecast collected brokerage and ROI'})
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['analysis_status'],'NOT_GENERATED')
        self.assertEqual(response.headers.get('cache-control'),'no-store')
        after=[]
        for model in [AIRequestRecord,EntitlementReservation]:
            after.append(await self.f.db.scalar(select(func.count()).select_from(model).where(model.organization_id==self.f.org_a)))
        self.assertEqual(before,after)
