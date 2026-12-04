"""Actual PG Core read authority and missing workspace bootstrap capability."""
import asyncio
import unittest
import uuid
from datetime import UTC,datetime
from types import SimpleNamespace

from fastapi import Depends,HTTPException
from sqlalchemy import delete,event,func,select
from sqlalchemy.ext.asyncio import async_sessionmaker,create_async_engine

from v6_fixtures import DB_URL,POSTGRES,TenantFixture
from app.dependencies import get_current_broker,get_current_tenant,get_db
from app.main import app
from app.models.broker import Broker
from app.models.lead import Lead
from app.models.organization import Organization,OrganizationMember
from app.modules.follow_up.recovery_router import active_workspace, queue
from app.modules.follow_up.workspace_access import current_workspace,list_current_workspaces


class RecoveryWorkspaceAuthorityTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown);await self.f.setup()
        self.f.db.add(OrganizationMember(organization_id=self.f.org_a,broker_id=self.f.b,role='agent'))
        self.own=Lead(id=uuid.uuid4(),organization_id=self.f.org_a,broker_id=self.f.a,
            name='Synthetic own Core contact',phone='+12025550871')
        self.other=Lead(id=uuid.uuid4(),organization_id=self.f.org_a,broker_id=self.f.b,
            name='OTHER_ASSIGNMENT_PRIVATE_CORE',phone='+12025550872')
        self.foreign=Lead(id=uuid.uuid4(),organization_id=self.f.org_b,broker_id=self.f.b,
            name='FOREIGN_PRIVATE_CORE_CONTACT',phone='+12025550873')
        self.f.db.add_all([self.own,self.other,self.foreign]);await self.f.db.commit()
        self.ctx=SimpleNamespace(organization_id=str(self.f.org_a),broker_id=self.f.a,role='OWNER')

    async def core_queue(self,tenant=None):
        return await queue(q='',page=1,page_size=25,db=self.f.db,tenant=tenant or self.ctx)

    async def assert_queue_denied(self,tenant=None):
        result=None
        with self.subTest('current principal denial'):
            with self.assertRaises(HTTPException) as error:result=await self.core_queue(tenant)
            self.assertEqual(error.exception.status_code,403)
        with self.subTest('no private result'):
            self.assertNotIn('PRIVATE',str(result))

    async def test_actorless_workspace_claim_denies_before_sql(self):
        statements=[]
        def before(*args):statements.append(True)
        event.listen(self.f.engine.sync_engine,'before_cursor_execute',before)
        try:
            with self.subTest('actorless denial'):
                with self.assertRaises(HTTPException) as error:
                    await active_workspace(self.f.db,SimpleNamespace(organization_id=str(self.f.org_a),broker_id=None,role='OWNER'))
                self.assertEqual(error.exception.status_code,403)
        finally:event.remove(self.f.engine.sync_engine,'before_cursor_execute',before)
        self.assertEqual(statements,[])

    async def test_nonmember_context_cannot_read_foreign_queue(self):
        await self.assert_queue_denied(SimpleNamespace(organization_id=str(self.f.org_b),broker_id=self.f.a,role='OWNER'))

    async def test_revoked_membership_is_not_replaced_by_cached_owner_claim(self):
        await self.f.db.execute(delete(OrganizationMember).where(OrganizationMember.organization_id==self.f.org_a,
            OrganizationMember.broker_id==self.f.a));await self.f.db.commit()
        await self.assert_queue_denied()

    async def test_current_agent_scope_overrides_stale_owner_claim(self):
        member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a));member.role='agent'
        await self.f.db.commit();result=await self.core_queue()
        with self.subTest('assignment'):self.assertNotIn('OTHER_ASSIGNMENT_PRIVATE_CORE',str(result))
        with self.subTest('current role'):self.assertEqual(result['workspace']['role'],'AGENT')
        with self.subTest('own contact'):self.assertIn('Synthetic own Core contact',str(result))
        self.assertEqual(self.ctx.role,'OWNER')

    async def test_current_viewer_cannot_use_stale_owner_claim(self):
        member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a));member.role='viewer'
        await self.f.db.commit();await self.assert_queue_denied()

    async def test_suspended_actor_cannot_use_cached_workspace_claim(self):
        actor=await self.f.db.get(Broker,self.f.a);actor.onboarding_status='SUSPENDED'
        await self.f.db.commit();await self.assert_queue_denied()

    async def test_nonexistent_actor_does_not_inherit_owner_scope(self):
        await self.assert_queue_denied(SimpleNamespace(organization_id=str(self.f.org_a),broker_id=uuid.uuid4(),role='OWNER'))

    async def test_workspace_role_response_uses_current_membership(self):
        result=await self.core_queue(SimpleNamespace(organization_id=str(self.f.org_a),broker_id=self.f.a,role='AGENT'))
        self.assertEqual(result['workspace']['role'],'OWNER')
        self.assertIn('OTHER_ASSIGNMENT_PRIVATE_CORE',str(result))

    async def test_core_http_private_results_are_no_store_in_development_too(self):
        response=await self.f.client.get('/api/v1/recovery/queue',
            headers={'X-WefyLabs-Organization-Id':str(self.f.org_a)})
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.headers.get('cache-control'),'no-store')

    async def test_bootstrap_lists_only_current_actor_workspaces_without_prior_selection(self):
        response=await self.f.client.get('/api/v1/recovery/workspaces')
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.headers.get('cache-control'),'no-store')
        self.assertEqual([(row['id'],row['role']) for row in response.json()['items']],[(str(self.f.org_a),'OWNER')])
        self.assertNotIn(str(self.f.org_b),response.text)

    async def test_bootstrap_validation_is_no_store_and_omits_input_value(self):
        sentinel='SYNTHETIC_PRIVATE_QUERY_VALUE'
        response=await self.f.client.get('/api/v1/recovery/workspaces?page='+sentinel)
        self.assertEqual(response.status_code,422,response.text)
        self.assertEqual(response.headers.get('cache-control'),'no-store')
        self.assertNotIn(sentinel,response.text)
        self.assertIn('page',response.text)

    async def test_bootstrap_excludes_deleted_and_unsupported_memberships(self):
        self.f.db.add(OrganizationMember(organization_id=self.f.org_b,broker_id=self.f.a,role='manager'))
        await self.f.db.commit()
        response=await self.f.client.get('/api/v1/recovery/workspaces')
        self.assertEqual(response.status_code,200,response.text);self.assertEqual(len(response.json()['items']),2)
        org=await self.f.db.get(Organization,self.f.org_b);org.deleted_at=datetime.now(UTC)
        member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a));member.role='viewer'
        await self.f.db.commit()
        response=await self.f.client.get('/api/v1/recovery/workspaces')
        self.assertEqual(response.status_code,200,response.text);self.assertEqual(response.json()['items'],[])

    async def test_bootstrap_does_not_invent_workspace_after_membership_revocation(self):
        await self.f.db.execute(delete(OrganizationMember).where(OrganizationMember.organization_id==self.f.org_a,
            OrganizationMember.broker_id==self.f.a));await self.f.db.commit()
        response=await self.f.client.get('/api/v1/recovery/workspaces')
        self.assertEqual(response.status_code,200,response.text);self.assertEqual(response.json()['items'],[])
        self.assertFalse(response.json()['has_more'])

    async def test_bootstrap_paginates_current_memberships_without_actor_override(self):
        private_org=Organization(id=uuid.uuid4(),name='FOREIGN_PRIVATE_BOOTSTRAP',slug='private-bootstrap-'+uuid.uuid4().hex)
        self.f.db.add(private_org);await self.f.db.flush()
        self.f.db.add(OrganizationMember(organization_id=private_org.id,broker_id=self.f.b,role='owner'))
        self.f.db.add(OrganizationMember(organization_id=self.f.org_b,broker_id=self.f.a,role='manager'))
        await self.f.db.commit()
        first=await self.f.client.get('/api/v1/recovery/workspaces?page_size=1&actor_id='+str(self.f.b))
        second=await self.f.client.get('/api/v1/recovery/workspaces?page_size=1&page=2')
        self.assertEqual(first.status_code,200,first.text);self.assertEqual(second.status_code,200,second.text)
        self.assertEqual([x['id'] for x in first.json()['items']+second.json()['items']],
            [str(self.f.org_a),str(self.f.org_b)])
        self.assertTrue(first.json()['has_more']);self.assertFalse(second.json()['has_more'])
        self.assertNotIn('FOREIGN_PRIVATE_BOOTSTRAP',first.text+second.text)

    async def test_bootstrap_actorless_and_unbounded_direct_calls_reject_before_sql(self):
        statements=[]
        def before(*args):statements.append(True)
        event.listen(self.f.engine.sync_engine,'before_cursor_execute',before)
        try:
            for actor,values,status in [(None,{},403),(self.f.a,{'page_size':1000},422),
                (self.f.a,{'page':True},422),(self.f.a,{'page':0},422)]:
                with self.subTest(values=values,actor_missing=actor is None):
                    with self.assertRaises(HTTPException) as error:await list_current_workspaces(self.f.db,actor,**values)
                    self.assertEqual(error.exception.status_code,status)
        finally:event.remove(self.f.engine.sync_engine,'before_cursor_execute',before)
        self.assertEqual(statements,[])

    async def test_bootstrap_invalid_jwt_does_not_return_workspace_names(self):
        response=await self.f.client.get('/api/v1/recovery/workspaces',headers={'Authorization':'Bearer synthetic-invalid'})
        self.assertEqual(response.status_code,401,response.text)
        self.assertEqual(response.headers.get('cache-control'),'no-store')
        self.assertNotIn('Synthetic A',response.text)

    async def test_http_role_change_after_tenant_resolution_rechecks_database_role(self):
        async def resolve_then_change(db=Depends(get_db),broker=Depends(get_current_broker)):
            tenant=await get_current_tenant(current_broker=broker,db=db,requested_organization_id=str(self.f.org_a))
            member=await db.get(OrganizationMember,(self.f.org_a,self.f.a));member.role='agent';await db.commit()
            return tenant
        app.dependency_overrides[get_current_tenant]=resolve_then_change
        try:response=await self.f.client.get('/api/v1/recovery/queue')
        finally:app.dependency_overrides.pop(get_current_tenant,None)
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['workspace']['role'],'AGENT')
        self.assertNotIn('OTHER_ASSIGNMENT_PRIVATE_CORE',response.text)
        self.assertIn('Synthetic own Core contact',response.text)


class RecoveryWorkspaceLockOrderTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        if not POSTGRES:self.skipTest('Independent PostgreSQL sessions required')
        self.engine=create_async_engine(DB_URL)
        self.factory=async_sessionmaker(self.engine,expire_on_commit=False)
        self.org_id,self.actor_id=uuid.uuid4(),uuid.uuid4()
        self.slug='v6-workspace-lock-'+uuid.uuid4().hex;self.email=self.slug+'@example.invalid'
        self.addAsyncCleanup(self.cleanup_owned_rows)
        async with self.factory() as db:
            db.add_all([Organization(id=self.org_id,name='Synthetic workspace lock proof',slug=self.slug),
                Broker(id=self.actor_id,name='Synthetic workspace actor',email=self.email)])
            await db.flush()
            db.add(OrganizationMember(organization_id=self.org_id,broker_id=self.actor_id,role='owner'))
            await db.commit()

    async def cleanup_owned_rows(self):
        try:
            async with self.factory() as db:
                org=await db.get(Organization,self.org_id);actor=await db.get(Broker,self.actor_id)
                if org is None:
                    self.assertIsNone(actor);return
                self.assertEqual(org.slug,self.slug);self.assertIsNotNone(actor);self.assertEqual(actor.email,self.email)
                self.assertEqual(await db.scalar(select(func.count()).select_from(Lead).where(Lead.organization_id==self.org_id)),0)
                self.assertEqual(await db.scalar(select(func.count()).select_from(OrganizationMember).where(
                    OrganizationMember.organization_id==self.org_id)),1)
                await db.execute(delete(OrganizationMember).where(OrganizationMember.organization_id==self.org_id,
                    OrganizationMember.broker_id==self.actor_id))
                await db.execute(delete(Broker).where(Broker.id==self.actor_id,Broker.email==self.email))
                await db.execute(delete(Organization).where(Organization.id==self.org_id,Organization.slug==self.slug))
                await db.commit()
                for model,column,value in [(Broker,Broker.id,self.actor_id),(Organization,Organization.id,self.org_id)]:
                    self.assertEqual(await db.scalar(select(func.count()).select_from(model).where(column==value)),0)
                self.assertEqual(await db.scalar(select(func.count()).select_from(OrganizationMember).where(
                    OrganizationMember.organization_id==self.org_id)),0)
        finally:await self.engine.dispose()

    async def test_two_import_boundary_acquisitions_do_not_upgrade_shared_workspace_locks(self):
        reached=set();both=asyncio.Event()
        class BeforeExclusive:
            def __init__(self,db,index):self.db=db;self.index=index
            def __getattr__(self,name):return getattr(self.db,name)
            async def scalar(self,statement,*args,**kwargs):
                lock=getattr(statement,'_for_update_arg',None)
                if lock is not None and not lock.read:
                    reached.add(self.index)
                    if len(reached)==2:both.set()
                    await asyncio.wait_for(both.wait(),timeout=4)
                return await self.db.scalar(statement,*args,**kwargs)
        async def acquire(index):
            async with self.factory() as db:
                org,actor,role=await current_workspace(BeforeExclusive(db,index),self.org_id,self.actor_id,exclusive=True)
                result=(org.id,actor,role)
                await db.commit();return result
        values=await asyncio.wait_for(asyncio.gather(acquire(1),acquire(2)),timeout=8)
        self.assertEqual(reached,{1,2})
        self.assertEqual(values,[(self.org_id,self.actor_id,'owner')]*2)
