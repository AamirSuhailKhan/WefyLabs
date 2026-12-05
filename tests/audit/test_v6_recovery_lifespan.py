"""Preview lifecycle must not initialize unreviewed subscriber/provider paths."""
import asyncio
import unittest
from contextlib import ExitStack
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import app.main as application
from app.infrastructure.security.recovery_profile import LEGACY_DEVELOPMENT, RECOVERY_PREVIEW


class RecoveryLifespanTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.connection=SimpleNamespace(run_sync=AsyncMock())
        self.begin_context=AsyncMock()
        self.begin_context.__aenter__.return_value=self.connection
        self.engine=SimpleNamespace(dialect=SimpleNamespace(name='postgresql'),
            begin=Mock(return_value=self.begin_context),dispose=AsyncMock())
        self.register=Mock();self.channels=Mock()
        self.app=SimpleNamespace(state=SimpleNamespace(application_profile=RECOVERY_PREVIEW))

    def configured(self, profile=RECOVERY_PREVIEW):
        stack=ExitStack()
        stack.enter_context(patch.object(application,'APPLICATION_PROFILE',profile))
        stack.enter_context(patch.object(application,'engine',self.engine))
        stack.enter_context(patch.object(application,'register_default_subscribers',self.register))
        stack.enter_context(patch('app.modules.communication.channel_manager.manager.get_channel_manager',self.channels))
        stack.enter_context(patch.object(application.settings,'AUTO_CREATE_SCHEMA_ON_STARTUP',False))
        return stack

    async def test_preview_yields_without_subscribers_channel_warmup_or_database_setup(self):
        with self.configured():
            async with application.lifespan(self.app):
                self.register.assert_not_called();self.channels.assert_not_called()
                self.engine.begin.assert_not_called()
            self.engine.dispose.assert_awaited_once()

    async def test_preview_sqlite_does_not_implicitly_create_schema(self):
        self.engine.dialect.name='sqlite'
        with self.configured():
            async with application.lifespan(self.app):pass
        self.engine.begin.assert_not_called()
        self.connection.run_sync.assert_not_awaited()
        self.engine.dispose.assert_awaited_once()

    async def test_preview_disposes_engine_when_application_body_fails(self):
        class BodyFailure(Exception):pass
        with self.configured():
            with self.assertRaises(BodyFailure):
                async with application.lifespan(self.app):raise BodyFailure('Synthetic body failure')
        self.engine.dispose.assert_awaited_once()

    async def test_preview_disposes_engine_on_actual_task_cancellation(self):
        started=asyncio.Event()
        async def serve():
            async with application.lifespan(self.app):
                started.set();await asyncio.Event().wait()
        with self.configured():
            task=asyncio.create_task(serve())
            try:
                await asyncio.wait_for(started.wait(),2)
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):await task
            finally:
                if not task.done():
                    task.cancel()
                    await asyncio.gather(task,return_exceptions=True)
        self.engine.dispose.assert_awaited_once()

    async def test_mutable_app_metadata_cannot_enable_legacy_startup(self):
        self.app.state.application_profile=LEGACY_DEVELOPMENT
        with self.configured():
            async with application.lifespan(self.app):pass
        self.register.assert_not_called();self.channels.assert_not_called()

    async def test_legacy_development_retains_subscriber_and_channel_initialization(self):
        with self.configured(LEGACY_DEVELOPMENT):
            async with application.lifespan(self.app):pass
        self.register.assert_called_once();self.channels.assert_called_once()
        self.engine.begin.assert_not_called()
        self.engine.dispose.assert_awaited_once()


class FreshRecoveryLifespanTests(unittest.TestCase):
    def test_actual_production_lifespan_with_no_provider_or_database_setup(self):
        from test_v6_worker_startup_profile import FreshWorkerCliProfileTests
        FreshWorkerCliProfileTests.probe(self,'http-lifespan',True)
