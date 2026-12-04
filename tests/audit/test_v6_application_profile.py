"""Restricted preview configuration, CORS ordering and actual synthetic PG/JWT scope."""
import json
import subprocess
import sys
import traceback
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi import FastAPI
from fastapi.routing import APIRoute
from pydantic import ValidationError
from sqlalchemy import event
from starlette.middleware.cors import CORSMiddleware

from app.infrastructure.security.recovery_profile import (
    LEGACY_DEVELOPMENT, RECOVERY_PREVIEW, install_recovery_preview,
    recovery_preview_operations, resolve_application_profile,
)
from app.infrastructure.security.release_surface import ReleaseSurfaceGate, SurfaceConfigurationError, SurfaceOperation


def selected(path,endpoint):
    return SurfaceOperation('GET',path,endpoint.__module__+'.'+endpoint.__qualname__)


def preview_settings(**changes):
    from app.common.config.validated_settings import EnterpriseSettings
    values={'ENV':'production','APPLICATION_PROFILE':RECOVERY_PREVIEW,
        'SECRET_KEY':'v6-synthetic-config-validation-not-a-real-secret',
        'SUPABASE_JWT_SECRET':'v6-synthetic-jwt-validation-not-a-real-secret',
        'DATABASE_URL':'postgresql+asyncpg://synthetic:synthetic@127.0.0.1:1/synthetic'}
    return EnterpriseSettings(_env_file=None,**(values|changes))


class ApplicationProfilePolicyTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.app=FastAPI();self.calls=[]
        @self.app.get('/selected')
        async def endpoint():self.calls.append('selected');return {'recorded':True}
        @self.app.options('/selected')
        async def unsafe_options():self.calls.append('unselected-options');return {'unexpected':True}
        @self.app.post('/outside')
        async def outside():self.calls.append('outside');return {'unexpected':True}
        self.endpoint=endpoint
        self.app.add_middleware(CORSMiddleware,allow_origins=['https://synthetic.example.invalid'],
            allow_methods=['GET','POST'],allow_headers=['Authorization'],allow_credentials=True)
        self.operations=[selected('/selected',endpoint)]

    async def test_environment_defaults_preserve_development_and_restrict_deployed_profiles(self):
        for env in ['production','prod','staging',' PRODUCTION ']:
            with self.subTest(env=env):self.assertEqual(resolve_application_profile(env),RECOVERY_PREVIEW)
        for env in ['development','dev','local','testing','test']:
            with self.subTest(env=env):self.assertEqual(resolve_application_profile(env),LEGACY_DEVELOPMENT)

    async def test_unknown_environment_profile_and_deployed_legacy_reject(self):
        for env,profile in [('',None),('unclassified',None),('production',LEGACY_DEVELOPMENT),
            ('staging',LEGACY_DEVELOPMENT),('testing','unreviewed')]:
            with self.subTest(env=env,profile=profile):
                with self.assertRaises(SurfaceConfigurationError):resolve_application_profile(env,profile)

    async def test_preview_refuses_live_external_actions(self):
        for env in ['production','staging','testing']:
            with self.subTest(env=env):
                with self.assertRaises(SurfaceConfigurationError):
                    resolve_application_profile(env,RECOVERY_PREVIEW,live_external_actions=True)

    async def test_noncanonical_prefix_is_not_silently_accepted(self):
        with self.assertRaises(SurfaceConfigurationError):recovery_preview_operations('/unreviewed')

    async def test_installed_profile_allows_cors_preflight_without_options_handler(self):
        install_recovery_preview(self.app,operations=self.operations)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app),base_url='http://profile.invalid') as client:
            response=await client.options('/selected',headers={'Origin':'https://synthetic.example.invalid',
                'Access-Control-Request-Method':'GET'})
            self.assertEqual(response.status_code,200);self.assertEqual(self.calls,[])
            response=await client.options('/selected')
            self.assertEqual(response.status_code,503);self.assertEqual(self.calls,[])
            response=await client.get('/selected',headers={'Origin':'https://synthetic.example.invalid'})
            self.assertEqual(response.status_code,200);self.assertEqual(response.headers['cache-control'],'no-store')
            self.assertEqual(response.headers['access-control-allow-origin'],'https://synthetic.example.invalid')
        self.assertEqual(self.calls,['selected'])

    async def test_denial_precedes_inner_idempotency_or_other_middleware(self):
        calls=[]
        class Inner:
            def __init__(self,app):self.app=app
            async def __call__(self,scope,receive,send):calls.append(scope['type']);await self.app(scope,receive,send)
        # Preserve the required CORS outer layer when adding the synthetic inner.
        from starlette.middleware import Middleware
        self.app.user_middleware.append(Middleware(Inner))
        install_recovery_preview(self.app,operations=self.operations)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app),base_url='http://profile.invalid') as client:
            response=await client.post('/outside',json={'APPLICATION_PROFILE':LEGACY_DEVELOPMENT},
                headers={'X-Application-Profile':LEGACY_DEVELOPMENT})
        self.assertEqual(response.status_code,503);self.assertEqual(calls,[]);self.assertEqual(self.calls,[])

    async def test_profile_pins_identity_before_first_request(self):
        install_recovery_preview(self.app,operations=self.operations)
        async def substitute():self.calls.append('substitute');return {'unexpected':True}
        substitute.__module__=self.endpoint.__module__;substitute.__qualname__=self.endpoint.__qualname__
        self.app.router.routes.insert(0,APIRoute('/selected',substitute,methods=['GET']))
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app),base_url='http://profile.invalid') as client:
            response=await client.get('/selected')
        self.assertEqual(response.status_code,503);self.assertEqual(self.calls,[])

    async def test_missing_cors_duplicate_installation_and_late_installation_reject(self):
        app=FastAPI()
        with self.assertRaises(SurfaceConfigurationError):install_recovery_preview(app,operations=self.operations)
        install_recovery_preview(self.app,operations=self.operations)
        with self.assertRaises(SurfaceConfigurationError):install_recovery_preview(self.app,operations=self.operations)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app),base_url='http://profile.invalid') as client:
            await client.get('/selected')
        with self.assertRaises(SurfaceConfigurationError):install_recovery_preview(self.app,operations=self.operations)

    async def test_deployed_import_installs_actual_main_profile_before_serving(self):
        # This subprocess uses fresh synthetic settings, no lifespan or server.
        root=Path(__file__).resolve().parents[2]
        sys.path.insert(0,str(root/'scripts/launch'))
        from safe_runtime import clean_environment
        env=clean_environment()
        env.update(ENV='staging',SECRET_KEY='v6-synthetic-profile-config-key-not-a-real-secret',
            DATABASE_URL='postgresql+asyncpg://synthetic:synthetic@127.0.0.1:1/synthetic',
            ENV_FILE=str(root/'nonexistent-synthetic-profile.env'),APPLICATION_PROFILE=RECOVERY_PREVIEW)
        code=('import sys,json;sys.path.insert(0,'+repr(str(root/'scripts/launch'))+');'
            'from safe_runtime import install_guard;install_guard();'
            'from app.main import app;'
            'print("PROFILE_RESULT="+json.dumps({"profile":app.state.application_profile,'
            '"operations":len(app.state.recovery_preview_operations)}))')
        for environment in ['staging','production']:
            with self.subTest(environment=environment):
                env['ENV']=environment
                result=subprocess.run([sys.executable,'-c',code],cwd=root/'apps/api',env=env,
                    capture_output=True,text=True,encoding='utf-8',timeout=45)
                self.assertEqual(result.returncode,0,result.stdout[-1500:]+result.stderr[-1500:])
                markers=[x for x in result.stdout.splitlines() if x.startswith('PROFILE_RESULT=')]
                self.assertEqual(len(markers),1)
                self.assertEqual(json.loads(markers[0].split('=',1)[1]),{'profile':RECOVERY_PREVIEW,'operations':28})

    async def test_preview_does_not_require_unused_connector_accounts(self):
        settings=preview_settings()
        self.assertFalse(settings.LIVE_EXTERNAL_ACTIONS_ENABLED)
        self.assertFalse(settings.GOOGLE_CLIENT_ID)
        # Placeholder defaults are not readiness and are never used by this profile.
        self.assertEqual(settings.APPLICATION_PROFILE,RECOVERY_PREVIEW)

    async def test_preview_keeps_core_signing_database_and_ddl_guards(self):
        for values,field in [({'SECRET_KEY':'short'},'SECRET_KEY'),
            ({'SUPABASE_JWT_SECRET':'placeholder'},'SUPABASE_JWT_SECRET'),
            ({'SUPABASE_JWT_SECRET':''},'SUPABASE_JWT_SECRET'),
            ({'SUPABASE_JWT_SECRET':'short'},'SUPABASE_JWT_SECRET'),
            ({'SUPABASE_JWT_SECRET':'PLACEHOLDER_'+'x'*40},'SUPABASE_JWT_SECRET'),
            ({'DATABASE_URL':'sqlite+aiosqlite:///:memory:'},'SQLite'),
            ({'AUTO_CREATE_SCHEMA_ON_STARTUP':True},'AUTO_CREATE_SCHEMA_ON_STARTUP')]:
            with self.subTest(field=field):
                with self.assertRaises(ValueError) as error:preview_settings(**values)
                self.assertIn(field,str(error.exception))

    async def test_explicit_invalid_connector_configuration_is_not_accepted(self):
        cases=[({'WHATSAPP_VERIFY_TOKEN':'placeholder'},'WHATSAPP_VERIFY_TOKEN'),
            ({'RAZORPAY_KEY_ID':'rzp_test_placeholder'},'RAZORPAY_KEY_ID'),
            ({'GOOGLE_CLIENT_ID':'placeholder'},'GOOGLE_CLIENT_ID'),
            ({'KNOWLEDGE_OCR_PROVIDER':'mock'},'KNOWLEDGE_OCR_PROVIDER'),
            ({'STORAGE_BACKEND':'local','ALLOW_LOCAL_STORAGE_IN_PROD':False},'STORAGE_BACKEND')]
        for values,field in cases:
            with self.subTest(field=field):
                with self.assertRaises(ValueError) as error:preview_settings(**values)
                self.assertIn(field,str(error.exception))

    async def test_whitespace_environment_cannot_bypass_system_security(self):
        with self.assertRaises(ValueError) as error:preview_settings(ENV=' production ',SECRET_KEY='short')
        self.assertIn('SECRET_KEY',str(error.exception))
        self.assertEqual(preview_settings(ENV=' production ').ENV,'production')

    async def test_live_billing_and_broad_deployed_profile_are_unavailable(self):
        with self.assertRaises(ValueError) as error:preview_settings(RAZORPAY_ENVIRONMENT='live')
        self.assertIn('Live billing',str(error.exception))
        with self.assertRaises(ValueError):preview_settings(APPLICATION_PROFILE=LEGACY_DEVELOPMENT)

    async def test_settings_loader_does_not_log_or_rethrow_sensitive_exception_text(self):
        from app.common.config import validated_settings as config
        sentinel='SYNTHETIC_CONFIGURATION_VALUE_DO_NOT_LOG'
        failures=[ValueError(sentinel),ValidationError.from_exception_data('SyntheticSettings',
            [{'type':'string_type','loc':('SECRET_KEY',),'input':sentinel}])]
        for failure in failures:
            observed=None
            with patch.object(config,'EnterpriseSettings',side_effect=failure):
                with self.assertLogs(config.logger,level='ERROR') as captured:
                    try:config.load_settings()
                    except Exception as error:observed=error
            with self.subTest(kind=type(failure).__name__,check='logger'):
                self.assertNotIn(sentinel,' '.join(captured.output))
            with self.subTest(kind=type(failure).__name__,check='failure type'):
                self.assertIsInstance(observed,RuntimeError)
            with self.subTest(kind=type(failure).__name__,check='standard traceback'):
                self.assertNotIn(sentinel,''.join(traceback.format_exception(observed)))


class ActualRecoveryProfileTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        from v6_fixtures import TenantFixture
        from app.main import app
        from app.models.lead import Lead
        self.f=TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown);await self.f.setup()
        self.own=Lead(id=uuid.uuid4(),organization_id=self.f.org_a,broker_id=self.f.a,
            name='Synthetic preview own contact',phone='+12025550991')
        self.foreign=Lead(id=uuid.uuid4(),organization_id=self.f.org_b,broker_id=self.f.b,
            name='FOREIGN_PRIVATE_PREVIEW_CONTACT',phone='+12025550992')
        self.f.db.add_all([self.own,self.foreign]);await self.f.db.commit()
        gate=ReleaseSurfaceGate(app,registry=app,operations=recovery_preview_operations())
        self.client=httpx.AsyncClient(transport=httpx.ASGITransport(app=gate),base_url='http://profile.invalid',
            headers=self.f.client.headers)
        self.addAsyncCleanup(self.client.aclose)
        self.headers={'X-WefyLabs-Organization-Id':str(self.f.org_a)}

    async def test_actual_selected_queue_retains_current_tenant_scope(self):
        response=await self.client.get('/api/v1/recovery/queue',headers=self.headers)
        self.assertEqual(response.status_code,200,response.text)
        self.assertIn('Synthetic preview own contact',response.text)
        self.assertNotIn('FOREIGN_PRIVATE_PREVIEW_CONTACT',response.text)
        self.assertEqual(response.headers['cache-control'],'no-store')

    async def test_actual_selected_detail_denies_foreign_contact(self):
        response=await self.client.get('/api/v1/recovery/leads/'+str(self.foreign.id),headers=self.headers)
        self.assertEqual(response.status_code,404,response.text)
        self.assertNotIn('FOREIGN_PRIVATE',response.text);self.assertEqual(response.headers['cache-control'],'no-store')

    async def test_actual_legacy_and_alias_requests_deny_before_database_sql(self):
        statements=[]
        def before(*args):statements.append(True)
        event.listen(self.f.engine.sync_engine,'before_cursor_execute',before)
        try:
            for method,path in [('GET','/api/v1/followups/policies'),('POST','/api/v1/followups/'+str(self.own.id)+'/stop'),
                ('GET','/api/v1/v1/followups/analytics'),('GET','/api/v1/docs'),('POST','/api/v1/auth/register')]:
                with self.subTest(method=method,path=path):
                    response=await self.client.request(method,path,headers=self.headers)
                    self.assertEqual(response.status_code,503,response.text)
                    self.assertEqual(response.json()['detail']['code'],'FEATURE_OUTSIDE_ACTIVE_SURFACE')
                    self.assertEqual(response.headers['cache-control'],'no-store')
        finally:event.remove(self.f.engine.sync_engine,'before_cursor_execute',before)
        self.assertEqual(statements,[])

    async def test_selected_api_does_not_bypass_invalid_jwt(self):
        response=await self.client.get('/api/v1/recovery/queue',
            headers={**self.headers,'Authorization':'Bearer synthetic-invalid'})
        self.assertEqual(response.status_code,401,response.text)
        self.assertEqual(response.headers['cache-control'],'no-store')

    async def test_boot_health_has_process_scope_and_no_store(self):
        response=await self.client.get('/health/liveness')
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['status'],'alive');self.assertEqual(response.headers['cache-control'],'no-store')
