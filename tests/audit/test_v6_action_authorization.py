"""Persisted approval identity, replay binding and single-consumption boundaries."""
import asyncio
import unittest
import uuid
from datetime import UTC,datetime,timedelta

from sqlalchemy import func,select
from sqlalchemy.ext.asyncio import async_sessionmaker
from v6_fixtures import POSTGRES,TenantFixture
from app.infrastructure.ai_gateway.action_auth import AIActionAuthorizer
from app.models.ai_foundation_models import AIActionAuthorization
from app.models.organization import Organization,OrganizationMember
from app.models.broker import Broker


class ActionAuthorizationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(transactional=False,separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown);await self.f.setup()
        self.service=AIActionAuthorizer(self.f.db)
        self.resource=str(uuid.uuid4());self.key='synthetic-'+uuid.uuid4().hex

    def create_args(self,**changes):
        values={'organization_id':self.f.org_a,'actor_id':str(self.f.a),'action_type':'FOLLOW_UP',
            'resource_type':'lead','resource_id':self.resource,'parameters':{'body':'Synthetic reviewed text'},
            'ttl_seconds':300,'idempotency_key':self.key}
        values.update(changes);return values

    def verify_args(self,authorization_id,**changes):
        values={'authorization_id':authorization_id,'organization_id':self.f.org_a,'actor_id':str(self.f.a),'action_type':'FOLLOW_UP',
            'resource_type':'lead','resource_id':self.resource,'parameters':{'body':'Synthetic reviewed text'}}
        values.update(changes);return values

    async def test_same_external_key_cannot_return_another_tenants_authorization(self):
        first=await self.service.create_authorization(**self.create_args());await self.f.db.commit()
        second=await self.service.create_authorization(**self.create_args(organization_id=self.f.org_b,
            actor_id=str(self.f.b),resource_id=str(uuid.uuid4())))
        self.assertEqual(second.organization_id,self.f.org_b)
        self.assertNotEqual(first.id,second.id)

    async def test_changed_approval_content_or_policy_cannot_reuse_a_key(self):
        for change in [{'parameters':{'body':'Changed'}},{'action_type':'SEND_PROPERTY'},
            {'resource_id':str(uuid.uuid4())},{'safety_level':'EXECUTE'},{'ttl_seconds':301},
            {'confirmation_method':'model'}]:
            with self.subTest(change=change):
                key='synthetic-'+uuid.uuid4().hex
                await self.service.create_authorization(**self.create_args(idempotency_key=key))
                await self.f.db.commit()
                with self.assertRaises((ValueError,PermissionError)):
                    await self.service.create_authorization(**self.create_args(idempotency_key=key,**change))

    async def test_foreign_and_missing_authorizations_have_the_same_public_error(self):
        row=await self.service.create_authorization(**self.create_args(organization_id=self.f.org_b,actor_id=str(self.f.b)))
        await self.f.db.commit();messages=[]
        for value in [row.id,uuid.uuid4()]:
            with self.assertRaises(PermissionError) as error:await self.service.verify(**self.verify_args(value))
            messages.append(str(error.exception))
        self.assertEqual(messages[0],messages[1])

    async def test_revoked_human_membership_cannot_consume_its_old_approval(self):
        row=await self.service.create_authorization(**self.create_args());await self.f.db.commit()
        member=await self.f.db.scalar(select(OrganizationMember).where(
            OrganizationMember.organization_id==self.f.org_a,OrganizationMember.broker_id==self.f.a))
        member.role='viewer';await self.f.db.commit()
        with self.assertRaises(PermissionError):await self.service.verify(**self.verify_args(row.id))

    async def test_invalid_lifetimes_are_rejected_without_creating_rows(self):
        for value in [True,0,-1,901,3.5]:
            with self.subTest(value=value),self.assertRaises(ValueError):
                await self.service.create_authorization(**self.create_args(ttl_seconds=value,idempotency_key=str(uuid.uuid4())))
        count=await self.f.db.scalar(select(func.count()).select_from(AIActionAuthorization).where(
            AIActionAuthorization.organization_id==self.f.org_a))
        self.assertEqual(count,0)

    async def test_generated_key_fits_the_actual_database_column(self):
        row=await self.service.create_authorization(**self.create_args(idempotency_key=None))
        self.assertLessEqual(len(row.idempotency_key),120)

    @unittest.skipUnless(POSTGRES,'Independent approval locks require real PostgreSQL')
    async def test_two_cached_connections_can_consume_an_approval_only_once(self):
        row=await self.service.create_authorization(**self.create_args());await self.f.db.commit()
        factory=async_sessionmaker(self.f.engine,expire_on_commit=False)
        async with factory() as left,factory() as right:
            cached=[await db.get(AIActionAuthorization,row.id) for db in (left,right)]
            self.assertTrue(all(value.status=='authorized' for value in cached))
            async def consume(db):
                try:
                    await AIActionAuthorizer(db).verify(**self.verify_args(row.id))
                    await db.commit();return 'CONSUMED'
                except PermissionError:
                    await db.rollback();return 'DENIED'
            self.assertCountEqual(await asyncio.gather(consume(left),consume(right)),['CONSUMED','DENIED'])

    async def test_valid_exact_retry_preserves_one_approval_and_expiry(self):
        first=await self.service.create_authorization(**self.create_args());await self.f.db.commit()
        second=await self.service.create_authorization(**self.create_args())
        self.assertEqual(first.id,second.id);self.assertEqual(first.expires_at,second.expires_at)
        self.assertGreater(first.expires_at,datetime.now(UTC))

    async def test_missing_or_different_actor_cannot_consume_even_as_an_owner(self):
        self.f.db.add(OrganizationMember(organization_id=self.f.org_a,broker_id=self.f.b,role='owner'))
        await self.f.db.commit()
        row=await self.service.create_authorization(**self.create_args());await self.f.db.commit()
        for actor in [None,'ai_agent',str(self.f.b)]:
            with self.subTest(actor=actor),self.assertRaises(PermissionError):
                await self.service.verify(**self.verify_args(row.id,actor_id=actor))
        self.assertEqual(row.status,'authorized')
        await self.service.verify(**self.verify_args(row.id));await self.f.db.commit()
        self.assertEqual(row.status,'consumed')

    async def test_read_suggest_and_unbounded_legacy_lifetime_cannot_grant_execution(self):
        for level in ['READ','SUGGEST']:
            row=await self.service.create_authorization(**self.create_args(safety_level=level,idempotency_key=uuid.uuid4().hex))
            await self.f.db.commit()
            with self.subTest(level=level),self.assertRaises(PermissionError):
                await self.service.verify(**self.verify_args(row.id))
            self.assertEqual(row.status,'authorized')
        row=await self.service.create_authorization(**self.create_args())
        row.expires_at=row.created_at+timedelta(hours=2);await self.f.db.commit()
        with self.assertRaises(PermissionError):await self.service.verify(**self.verify_args(row.id))
        self.assertIsNone(row.consumed_at)

    async def test_viewer_suspended_and_deleted_workspace_cannot_issue(self):
        member=await self.f.db.scalar(select(OrganizationMember).where(
            OrganizationMember.organization_id==self.f.org_a,OrganizationMember.broker_id==self.f.a))
        broker=await self.f.db.get(Broker,self.f.a);org=await self.f.db.get(Organization,self.f.org_a)
        for kind in ['viewer','suspended','deleted']:
            member.role='viewer' if kind=='viewer' else 'owner'
            broker.onboarding_status='SUSPENDED' if kind=='suspended' else 'ONBOARDED'
            org.deleted_at=datetime.now(UTC) if kind=='deleted' else None
            await self.f.db.commit()
            with self.subTest(kind=kind),self.assertRaises(PermissionError):
                await self.service.create_authorization(**self.create_args(idempotency_key=uuid.uuid4().hex))

    async def test_non_json_nonfinite_and_oversized_content_is_never_coerced(self):
        nested={};cursor=nested
        for _ in range(34):cursor['next']={};cursor=cursor['next']
        for value in [{'v':float('nan')},{'v':float('inf')},{'v':uuid.uuid4()},
            {1:'implicit-key'},{'v':('tuple',)},['not-object'],{'v':'x'*65536},nested]:
            with self.subTest(kind=type(value).__name__),self.assertRaises(ValueError):
                await self.service.create_authorization(**self.create_args(parameters=value,idempotency_key=uuid.uuid4().hex))
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(AIActionAuthorization).where(
            AIActionAuthorization.organization_id==self.f.org_a)),0)

    async def test_preview_does_not_consume_and_rollback_undoes_consumption(self):
        row=await self.service.create_authorization(**self.create_args());await self.f.db.commit()
        row_id=row.id
        await self.service.verify(**self.verify_args(row_id,consume=False));await self.f.db.commit()
        self.assertEqual(row.status,'authorized');self.assertIsNone(row.consumed_at)
        await self.service.verify(**self.verify_args(row_id));await self.f.db.rollback()
        row=await self.f.db.get(AIActionAuthorization,row_id)
        self.assertEqual(row.status,'authorized');self.assertIsNone(row.consumed_at)
        await self.service.verify(**self.verify_args(row_id));await self.f.db.commit()
        with self.assertRaises(PermissionError):await self.service.create_authorization(**self.create_args())

    async def test_expired_approval_is_not_renewed_by_replay_or_consumption(self):
        row=await self.service.create_authorization(**self.create_args());await self.f.db.commit()
        row.created_at=datetime.now(UTC)-timedelta(seconds=400)
        row.expires_at=row.created_at+timedelta(seconds=300);await self.f.db.commit()
        original_expiry=row.expires_at
        with self.assertRaises(PermissionError):await self.service.create_authorization(**self.create_args())
        with self.assertRaises(PermissionError):await self.service.verify(**self.verify_args(row.id))
        self.assertEqual(row.expires_at,original_expiry);self.assertIsNone(row.consumed_at)

    @unittest.skipUnless(POSTGRES,'Independent approval locks require real PostgreSQL')
    async def test_parallel_same_key_creates_one_row_and_binding_conflict_is_denied(self):
        factory=async_sessionmaker(self.f.engine,expire_on_commit=False)
        async def issue(parameters):
            async with factory() as db:
                try:
                    row=await AIActionAuthorizer(db).create_authorization(**self.create_args(parameters=parameters))
                    await db.commit();return row.id
                except PermissionError:
                    await db.rollback();return 'DENIED'
        body={'body':'Synthetic reviewed text'}
        left,right=await asyncio.gather(issue(body),issue(body))
        self.assertEqual(left,right)
        self.assertEqual(await issue({'body':'Changed'}),'DENIED')
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(AIActionAuthorization).where(
            AIActionAuthorization.organization_id==self.f.org_a)),1)

    async def test_current_actor_is_forwarded_by_the_executor(self):
        from unittest.mock import AsyncMock,patch
        from types import SimpleNamespace
        from app.modules.ai_agent.action_executor import GovernedActionExecutor
        from app.modules.ai_agent.action_policy import ProposedActionDTO,NextBestActionType,ActionRiskTier
        row=await self.service.create_authorization(**self.create_args(action_type='FOLLOW_UP'))
        await self.f.db.commit()
        executor=GovernedActionExecutor(self.f.db)
        proposal=ProposedActionDTO(action_type=NextBestActionType.FOLLOW_UP,risk_tier=ActionRiskTier.HIGH,
            reason='Synthetic reviewed follow-up',requires_authorization=True)
        with patch('app.modules.autonomous_loop.phase2_governance.get_policy_engine') as policy:
            policy.return_value.evaluate.return_value=SimpleNamespace(is_permitted=True)
            executor._dispatch=AsyncMock(return_value='synthetic-dispatch-double')
            result=await executor.execute(organization_id=self.f.org_a,actor_id=str(self.f.a),proposal=proposal,
                parameters=self.create_args()['parameters']|{'resource_id':self.resource},authorization_id=row.id)
            self.assertNotEqual(result,'synthetic-dispatch-double')
            executor._dispatch.assert_not_awaited()
            # Exact parameters, including resource identity, must be human-bound.
            params=self.create_args()['parameters']|{'resource_id':self.resource,
                'conversation_id':'synthetic-conversation','recipient':'synthetic-recipient','content':'Synthetic reviewed text'}
            exact=await self.service.create_authorization(**self.create_args(parameters=params,idempotency_key=uuid.uuid4().hex))
            result=await executor.execute(organization_id=self.f.org_a,actor_id=str(self.f.a),proposal=proposal,
                parameters=params,authorization_id=exact.id)
            self.assertEqual(result,'synthetic-dispatch-double')
            self.assertEqual(exact.status,'consumed')

    async def test_http_caller_cannot_impersonate_the_approvals_human(self):
        self.f.db.add(OrganizationMember(organization_id=self.f.org_a,broker_id=self.f.b,role='owner'))
        await self.f.db.commit()
        params={'resource_id':self.resource}
        row=await self.service.create_authorization(**self.create_args(actor_id=str(self.f.b),
            action_type='WAIT',parameters=params));await self.f.db.commit()
        response=await self.f.client.post('/api/v1/ai-agent/v1/agent/execute-action',
            headers={'X-WefyLabs-Organization-Id':str(self.f.org_a)},json={
                'actor_id':str(self.f.b),'action_type':'WAIT','parameters':params,'authorization_token':str(row.id)})
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json()['status'],'REJECTED')
        await self.f.db.refresh(row)
        self.assertEqual(row.status,'authorized');self.assertIsNone(row.consumed_at)

    async def test_model_boolean_cannot_bypass_a_state_changing_action_approval(self):
        from unittest.mock import AsyncMock,patch
        from types import SimpleNamespace
        from app.modules.ai_agent.action_executor import GovernedActionExecutor
        from app.modules.ai_agent.action_policy import ProposedActionDTO,NextBestActionType,ActionRiskTier
        executor=GovernedActionExecutor(self.f.db)
        proposal=ProposedActionDTO(action_type=NextBestActionType.FOLLOW_UP,risk_tier=ActionRiskTier.LOW,
            reason='Untrusted proposal',requires_authorization=False)
        with patch('app.modules.autonomous_loop.phase2_governance.get_policy_engine') as policy:
            policy.return_value.evaluate.return_value=SimpleNamespace(is_permitted=True)
            executor._dispatch=AsyncMock(return_value='synthetic-dispatch-double')
            result=await executor.execute(organization_id=self.f.org_a,actor_id=str(self.f.a),proposal=proposal,
                parameters={'resource_id':self.resource})
            self.assertNotEqual(result,'synthetic-dispatch-double');executor._dispatch.assert_not_awaited()

    async def test_known_policy_denial_does_not_burn_the_reviewed_approval(self):
        from unittest.mock import AsyncMock,patch
        from types import SimpleNamespace
        from app.modules.ai_agent.action_executor import GovernedActionExecutor
        from app.modules.ai_agent.action_policy import ProposedActionDTO,NextBestActionType,ActionRiskTier
        params={'resource_id':self.resource}
        row=await self.service.create_authorization(**self.create_args(parameters=params));await self.f.db.commit()
        executor=GovernedActionExecutor(self.f.db)
        proposal=ProposedActionDTO(action_type=NextBestActionType.FOLLOW_UP,risk_tier=ActionRiskTier.HIGH,
            reason='Synthetic reviewed action',requires_authorization=True)
        with patch('app.modules.autonomous_loop.phase2_governance.get_policy_engine') as policy:
            policy.return_value.evaluate.return_value=SimpleNamespace(is_permitted=False,block_reason='Synthetic deny',
                execution_mode=SimpleNamespace(value='SHADOW'),decision_id='synthetic-decision')
            executor._dispatch=AsyncMock()
            result=await executor.execute(organization_id=self.f.org_a,actor_id=str(self.f.a),proposal=proposal,
                parameters=params,authorization_id=row.id)
            self.assertEqual(result.status,'BLOCKED');executor._dispatch.assert_not_awaited()
        await self.f.db.commit();await self.f.db.refresh(row)
        self.assertEqual(row.status,'authorized');self.assertIsNone(row.consumed_at)
