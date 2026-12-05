"""Preview startup facade/CLI construction boundary, with base constructors spied."""
import tempfile
import unittest
import json
import os
import subprocess
import sys
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

from celery.apps.beat import Beat
from celery.apps.worker import Worker
from celery.worker.worker import WorkController

from app.celery_app import celery_app
from app.config import settings


class WorkerStartupProfileTests(unittest.TestCase):
    def setUp(self):
        self.application = type(celery_app)('v6-startup-constructor-probe', broker='memory://',
            backend='cache+memory://', include=[], set_as_current=False)
        self.addCleanup(self.application.close)

    def profile(self, environment='production', selected='recovery_preview'):
        stack = ExitStack()
        stack.enter_context(patch.object(settings, 'ENV', environment))
        stack.enter_context(patch.object(settings, 'APPLICATION_PROFILE', selected))
        stack.enter_context(patch.object(settings, 'LIVE_EXTERNAL_ACTIONS_ENABLED', False))
        return stack

    def assert_start_denied(self, name, base, **kwargs):
        with patch.object(base, '__init__', return_value=None) as constructor:
            with self.assertRaisesRegex(RuntimeError, 'RECOVERY_BACKGROUND_UNAVAILABLE'):
                getattr(self.application, name)(**kwargs)
            constructor.assert_not_called()

    def test_preview_worker_denies_before_base_initialization(self):
        with self.profile(): self.assert_start_denied('Worker', Worker)

    def test_preview_embedded_beat_worker_denies_before_initialization(self):
        with self.profile(): self.assert_start_denied('Worker', Worker, beat=True)

    def test_preview_embeddable_controller_denies_before_initialization(self):
        with self.profile(): self.assert_start_denied('WorkController', WorkController)

    def test_preview_beat_denies_before_base_initialization(self):
        with self.profile(): self.assert_start_denied('Beat', Beat)

    def test_deployed_default_without_profile_still_denies_worker(self):
        with self.profile(selected=None): self.assert_start_denied('Worker', Worker)

    def test_celery_configuration_override_cannot_broaden_preview(self):
        self.application.conf.update(application_profile='legacy_development')
        with self.profile(): self.assert_start_denied('Worker', Worker)

    def test_development_retains_all_three_construction_facades(self):
        with self.profile(environment='testing', selected='legacy_development'):
            for name, base in [('Worker', Worker), ('WorkController', WorkController), ('Beat', Beat)]:
                with self.subTest(facade=name), patch.object(base, '__init__', return_value=None) as constructor:
                    getattr(self.application, name)()
                    constructor.assert_called_once()

    def test_actual_worker_cli_uses_guarded_application_factory(self):
        def initialize(instance, *args, **kwargs): instance.exitcode = 0
        with self.profile(), patch.object(Worker, '__init__', initialize), patch.object(Worker, 'start', return_value=None):
            with self.assertRaisesRegex(RuntimeError, 'RECOVERY_BACKGROUND_UNAVAILABLE'):
                self.application.worker_main(['worker', '--pool', 'solo', '--concurrency', '1',
                    '--without-gossip', '--without-mingle', '--without-heartbeat'])

    def test_actual_beat_cli_uses_guard_before_scheduler_files(self):
        with tempfile.TemporaryDirectory(prefix='wefylabs-v6-beat-probe-') as folder:
            target = Path(folder).resolve()
            self.assertEqual(target.parent, Path(tempfile.gettempdir()).resolve())
            self.assertTrue(target.name.startswith('wefylabs-v6-beat-probe-'))
            with self.profile(), patch.object(Beat, '__init__', return_value=None), patch.object(Beat, 'run', return_value=None):
                with self.assertRaisesRegex(RuntimeError, 'RECOVERY_BACKGROUND_UNAVAILABLE'):
                    self.application.start(['beat', '--schedule', str(target/'schedule')])
            self.assertEqual(list(target.iterdir()), [])


class FreshWorkerCliProfileTests(unittest.TestCase):
    def probe(self, mode, explicit_profile):
        with tempfile.TemporaryDirectory(prefix='wefylabs-v6-worker-cli-') as folder:
            target=Path(folder).resolve()
            self.assertEqual(target.parent,Path(tempfile.gettempdir()).resolve())
            self.assertTrue(target.name.startswith('wefylabs-v6-worker-cli-'))
            empty=target/'empty.env';empty.write_text('',encoding='utf-8')
            env=dict(os.environ)
            env.pop('APPLICATION_PROFILE',None)
            env.update(ENV='production',ENV_FILE=str(empty),LIVE_EXTERNAL_ACTIONS_ENABLED='false',
                SECRET_KEY='v6-synthetic-config-validation-not-a-real-secret',
                SUPABASE_JWT_SECRET='v6-synthetic-jwt-validation-not-a-real-secret',
                DATABASE_URL='postgresql+asyncpg://synthetic:synthetic@127.0.0.1:1/synthetic',
                REDIS_URL='redis://127.0.0.1:1/0')
            if explicit_profile:env['APPLICATION_PROFILE']='recovery_preview'
            process=subprocess.run([sys.executable,str(Path(__file__).with_name('v6_worker_startup_probe.py')),mode],
                cwd=target,env=env,capture_output=True,text=True,encoding='utf-8',timeout=20)
            lines=[line for line in process.stdout.splitlines() if line.startswith('V6_WORKER_STARTUP_PROBE=')]
            self.assertEqual(len(lines),1,'Fresh CLI must return a bounded synthetic result')
            result=json.loads(lines[0].split('=',1)[1])
            self.assertEqual(process.returncode,0,result)
            if mode=='http-lifespan':
                self.assertEqual(result['profile'],'recovery_preview')
                self.assertTrue(result['lifespan_entered'] and result['lifespan_exited'],result)
                self.assertTrue(result['subscribers_unchanged'] and result['channel_manager_unchanged'],result)
                self.assertEqual(result['initial_handler_count'],0,result)
            else:self.assertTrue(result['guard_error'],result)
            self.assertEqual(result['python_network_entrypoint_calls'],0)
            self.assertEqual(sorted(path.name for path in target.iterdir()),['empty.env'])

    def test_fresh_worker_cli_rejects_preview_before_python_network_calls(self):
        self.probe('worker',True)

    def test_fresh_beat_cli_defaults_to_preview_without_scheduler_file(self):
        self.probe('beat',False)
