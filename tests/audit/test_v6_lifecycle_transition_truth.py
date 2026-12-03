"""Actual PG lifecycle graph/current-parent checks; no contact/provider work."""
import asyncio
import unittest
import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, event, func, select, text, update
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from v6_fixtures import DB_URL, POSTGRES, TenantFixture
from app.models.broker import Broker
from app.models.crm_models import Task
from app.models.follow_up_models import CommunicationConsent
from app.models.lead import Lead
from app.models.organization import Organization, OrganizationMember
from app.modules.global_.consent.withdrawal import suppress_contact
from app.modules.follow_up.lifecycle.lifecycle_manager import LeadLifecycleManager


class LifecycleTransitionTruthTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown)
        await self.f.setup()
        self.lead=Lead(id=uuid.uuid4(),organization_id=self.f.org_a,broker_id=self.f.a,
            name='Synthetic lifecycle contact',phone='+12025550801',pipeline_stage='new',status='pending')
        self.f.db.add(self.lead);await self.f.db.commit();await self.f.db.refresh(self.lead)
        self.manager=LeadLifecycleManager(self.f.db)

    async def assert_rejected_without_change(self,target):
        before=(self.lead.pipeline_stage,self.lead.status,self.lead.updated_at)
        statements=[]
        def capture(connection,cursor,statement,*args):statements.append(statement.strip().split()[0].upper())
        event.listen(self.f.engine.sync_engine,'before_cursor_execute',capture)
        error=None
        try:
            try:await self.manager.transition_lead(self.lead,target,reason='Synthetic invalid transition')
            except ValueError as caught:error=caught
        finally:event.remove(self.f.engine.sync_engine,'before_cursor_execute',capture)
        await self.f.db.refresh(self.lead)
        with self.subTest('rejected'):self.assertIsNotNone(error)
        with self.subTest('unchanged'):self.assertEqual((self.lead.pipeline_stage,self.lead.status,self.lead.updated_at),before)
        with self.subTest('noDML'):self.assertFalse(set(statements)&{'INSERT','UPDATE','DELETE'})

    async def test_do_not_contact_cannot_be_resumed(self):
        self.lead.pipeline_stage='do_not_contact';await self.f.db.commit();await self.f.db.refresh(self.lead)
        await self.assert_rejected_without_change('ENGAGING')

    async def test_unknown_target_cannot_be_forced_into_record(self):
        await self.assert_rejected_without_change('NOT_A_LIFECYCLE_STAGE')

    async def test_unknown_current_stage_does_not_authorize_a_transition(self):
        self.lead.pipeline_stage='unknown_legacy_state';await self.f.db.commit();await self.f.db.refresh(self.lead)
        await self.assert_rejected_without_change('ENGAGING')

    async def test_unknown_same_state_is_not_a_valid_graph_edge(self):
        self.assertFalse(self.manager.can_transition('unknown_legacy_state','unknown_legacy_state'))

    async def test_current_valid_transition_is_saved(self):
        self.assertEqual(await self.manager.transition_lead(self.lead,'ENGAGING'),'ENGAGING')
        await self.f.db.refresh(self.lead)
        self.assertEqual(self.lead.pipeline_stage,'engaging')
        self.assertEqual(self.lead.status,'pending')

    async def test_current_known_noop_does_not_commit(self):
        commits=[]
        def after_commit(*args):commits.append(True)
        event.listen(self.f.db.sync_session,'after_commit',after_commit)
        try:self.assertEqual(await self.manager.transition_lead(self.lead,'NEW'),'NEW')
        finally:event.remove(self.f.db.sync_session,'after_commit',after_commit)
        self.assertEqual(commits,[])

    async def test_deleted_contact_cannot_change_lifecycle(self):
        self.lead.deleted_at=datetime.now(UTC);await self.f.db.commit();await self.f.db.refresh(self.lead)
        await self.assert_rejected_without_change('ENGAGING')

    async def test_deleted_workspace_cannot_change_lifecycle(self):
        organization=await self.f.db.get(Organization,self.f.org_a);organization.deleted_at=datetime.now(UTC)
        await self.f.db.commit();await self.f.db.refresh(self.lead)
        await self.assert_rejected_without_change('ENGAGING')

    async def test_stale_object_cannot_overwrite_a_recorded_stop(self):
        await self.f.db.execute(update(Lead).where(Lead.id==self.lead.id).values(pipeline_stage='do_not_contact')
            .execution_options(synchronize_session=False));await self.f.db.commit()
        self.assertEqual(self.lead.pipeline_stage,'new')
        error=None
        try:await self.manager.transition_lead(self.lead,'ENGAGING')
        except ValueError as caught:error=caught
        current=await self.f.db.scalar(select(Lead.pipeline_stage).where(Lead.id==self.lead.id))
        with self.subTest('current stop preserved'):self.assertEqual(current,'do_not_contact')
        with self.subTest('rejected'):self.assertIsNotNone(error)

    async def test_pending_stage_edit_is_not_flushed_by_helper(self):
        self.lead.pipeline_stage='engaging'
        statements=[]
        def capture(connection,cursor,statement,*args):statements.append(statement.strip().split()[0].upper())
        event.listen(self.f.engine.sync_engine,'before_cursor_execute',capture)
        error=None
        try:
            try:await self.manager.transition_lead(self.lead,'QUALIFIED')
            except ValueError as caught:error=caught
        finally:event.remove(self.f.engine.sync_engine,'before_cursor_execute',capture)
        with self.f.db.no_autoflush:
            current=await self.f.db.scalar(select(Lead.pipeline_stage).where(Lead.id==self.lead.id))
        with self.subTest('uncommitted edit did not write'):self.assertEqual(current,'new')
        with self.subTest('rejected'):self.assertIsNotNone(error)
        with self.subTest('noDML'):self.assertFalse(set(statements)&{'INSERT','UPDATE','DELETE'})


    async def test_blank_current_stage_is_not_assumed_new(self):
        self.lead.pipeline_stage='';await self.f.db.commit();await self.f.db.refresh(self.lead)
        await self.assert_rejected_without_change('ENGAGING')

    async def test_invalid_input_and_transient_parent_deny_before_sql(self):
        statements=[]
        def capture(*args):statements.append(True)
        event.listen(self.f.engine.sync_engine,'before_cursor_execute',capture)
        try:
            for parent,target in [(self.lead,None),(Lead(id=uuid.uuid4(),organization_id=self.f.org_a),'ENGAGING')]:
                with self.subTest(target=target):
                    with self.assertRaises(ValueError):await self.manager.transition_lead(parent,target)
        finally:event.remove(self.f.engine.sync_engine,'before_cursor_execute',capture)
        self.assertEqual(statements,[])

    async def test_controlled_commit_failure_rolls_back_stage(self):
        def fail(session,*args):
            if self.lead in session.dirty:raise ValueError('Synthetic lifecycle persistence fault')
        event.listen(self.f.db.sync_session,'before_flush',fail)
        try:
            with self.assertRaisesRegex(ValueError,'Synthetic lifecycle persistence fault'):
                await self.manager.transition_lead(self.lead,'ENGAGING')
        finally:event.remove(self.f.db.sync_session,'before_flush',fail)
        await self.f.db.refresh(self.lead);self.assertEqual(self.lead.pipeline_stage,'new')

    async def test_noop_does_not_flush_unrelated_pending_work(self):
        task=Task(organization_id=str(self.f.org_a),broker_id=self.f.a,lead_id=self.lead.id,
            title='Synthetic pending caller work')
        self.f.db.add(task)
        self.assertEqual(await self.manager.transition_lead(self.lead,'NEW'),'NEW')
        with self.f.db.no_autoflush:
            self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(Task).where(
                Task.organization_id==str(self.f.org_a))),0)
        self.assertIn(task,self.f.db.new)


class LifecycleCommittedStopTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        if not POSTGRES:self.skipTest('Independent PostgreSQL sessions required')
        self.engine=create_async_engine(DB_URL)
        self.factory=async_sessionmaker(self.engine,expire_on_commit=False)
        self.org_id,self.actor_id,self.lead_id=uuid.uuid4(),uuid.uuid4(),uuid.uuid4()
        self.slug='v6-lifecycle-'+uuid.uuid4().hex
        self.email=self.slug+'@example.invalid'
        self.addAsyncCleanup(self.cleanup_owned_rows)
        async with self.factory() as db:
            db.add_all([Organization(id=self.org_id,name='Synthetic lifecycle locking test',slug=self.slug),
                Broker(id=self.actor_id,name='Synthetic lifecycle actor',email=self.email)])
            await db.flush()
            db.add_all([OrganizationMember(organization_id=self.org_id,broker_id=self.actor_id,role='owner'),
                Lead(id=self.lead_id,organization_id=self.org_id,broker_id=self.actor_id,
                    name='Synthetic lifecycle locking contact',phone='+12025550802',pipeline_stage='new')])
            await db.commit()

    async def cleanup_owned_rows(self):
        try:
            async with self.factory() as db:
                organization=await db.get(Organization,self.org_id)
                if organization is None:return
                self.assertEqual(organization.slug,self.slug)
                actor=await db.get(Broker,self.actor_id)
                self.assertIsNotNone(actor);self.assertEqual(actor.email,self.email)
                lead=await db.get(Lead,self.lead_id)
                self.assertIsNotNone(lead);self.assertEqual(lead.organization_id,self.org_id)
                self.assertEqual(lead.broker_id,self.actor_id)
                await db.execute(delete(CommunicationConsent).where(CommunicationConsent.organization_id==str(self.org_id),
                    CommunicationConsent.lead_id==str(self.lead_id)))
                await db.execute(delete(Lead).where(Lead.id==self.lead_id,Lead.organization_id==self.org_id))
                await db.execute(delete(OrganizationMember).where(OrganizationMember.organization_id==self.org_id,
                    OrganizationMember.broker_id==self.actor_id))
                await db.execute(delete(Broker).where(Broker.id==self.actor_id,Broker.email==self.email))
                await db.execute(delete(Organization).where(Organization.id==self.org_id,Organization.slug==self.slug))
                await db.commit()
                for model,column,value in [(Lead,Lead.id,self.lead_id),(Broker,Broker.id,self.actor_id),
                        (Organization,Organization.id,self.org_id)]:
                    self.assertEqual(await db.scalar(select(func.count()).select_from(model).where(column==value)),0)
                self.assertEqual(await db.scalar(select(func.count()).select_from(OrganizationMember).where(
                    OrganizationMember.organization_id==self.org_id)),0)
                self.assertEqual(await db.scalar(select(func.count()).select_from(CommunicationConsent).where(
                    CommunicationConsent.organization_id==str(self.org_id),CommunicationConsent.lead_id==str(self.lead_id))),0)
        finally:await self.engine.dispose()

    async def test_independently_committed_stop_wins_over_stale_session(self):
        async with self.factory() as first,self.factory() as withdrawal:
            stale=await first.get(Lead,self.lead_id)
            await suppress_contact(withdrawal,self.lead_id,self.org_id);await withdrawal.commit()
            self.assertEqual(stale.pipeline_stage,'new')
            with self.assertRaises(ValueError):await LeadLifecycleManager(first).transition_lead(stale,'ENGAGING')
            self.assertEqual(await first.scalar(select(Lead.pipeline_stage).where(Lead.id==self.lead_id)),'do_not_contact')
            self.assertEqual(await first.scalar(select(CommunicationConsent.status).where(
                CommunicationConsent.organization_id==str(self.org_id),CommunicationConsent.lead_id==str(self.lead_id))),
                'OPTED_OUT')

    async def test_noop_does_not_hold_contact_lock_against_stop(self):
        async with self.factory() as first,self.factory() as withdrawal:
            lead=await first.get(Lead,self.lead_id)
            self.assertEqual(await LeadLifecycleManager(first).transition_lead(lead,'NEW'),'NEW')
            async def stop():
                await suppress_contact(withdrawal,self.lead_id,self.org_id);await withdrawal.commit()
            task=asyncio.create_task(stop())
            try:await asyncio.wait_for(task,timeout=2)
            finally:
                await first.rollback()
                if not task.done():task.cancel()
                await asyncio.gather(task,return_exceptions=True)
            self.assertEqual(await withdrawal.scalar(select(Lead.pipeline_stage).where(Lead.id==self.lead_id)),
                'do_not_contact')

    async def test_overlapping_stop_lock_wins_before_transition_revalidation(self):
        await self.assert_overlapping_change(stop=True)

    async def test_raced_same_target_requires_refresh_instead_of_silent_success(self):
        await self.assert_overlapping_change(stop=False)

    async def assert_overlapping_change(self,stop):
        async with self.factory() as first,self.factory() as withdrawal,self.factory() as observer:
            stale=await first.get(Lead,self.lead_id)
            first_pid=await first.scalar(text('select pg_backend_pid()'))
            if stop:
                await suppress_contact(withdrawal,self.lead_id,self.org_id)
            else:
                parent=await withdrawal.scalar(select(Lead).where(Lead.id==self.lead_id).with_for_update())
                parent.pipeline_stage='engaging';await withdrawal.flush()
            reached=asyncio.Event()
            def before(connection,cursor,statement,*args):
                if 'FROM leads' in statement and 'FOR UPDATE' in statement:reached.set()
            event.listen(self.engine.sync_engine,'before_cursor_execute',before)
            task=asyncio.create_task(LeadLifecycleManager(first).transition_lead(stale,'ENGAGING'))
            try:
                await asyncio.wait_for(reached.wait(),timeout=5)
                locked=False;deadline=asyncio.get_running_loop().time()+5
                while asyncio.get_running_loop().time()<deadline:
                    kind=await observer.scalar(text('select wait_event_type from pg_stat_activity where pid=:pid'),
                        {'pid':first_pid})
                    await observer.commit()
                    if kind=='Lock':locked=True;break
                    await asyncio.sleep(.02)
                self.assertTrue(locked,'Owned transition backend did not reach the held PostgreSQL row lock')
                self.assertFalse(task.done())
                await withdrawal.commit()
                with self.assertRaises(ValueError):await asyncio.wait_for(task,timeout=5)
                await first.rollback()
                self.assertEqual(await first.scalar(select(Lead.pipeline_stage).where(Lead.id==self.lead_id)),
                    'do_not_contact' if stop else 'engaging')
                if not stop:
                    await suppress_contact(observer,self.lead_id,self.org_id);await observer.commit()
                    self.assertEqual(await observer.scalar(select(Lead.pipeline_stage).where(Lead.id==self.lead_id)),
                        'do_not_contact')
            finally:
                event.remove(self.engine.sync_engine,'before_cursor_execute',before)
                if not task.done():task.cancel()
                await withdrawal.rollback()
                await asyncio.gather(task,return_exceptions=True)
