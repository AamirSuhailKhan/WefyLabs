"""Evidence state must survive startup/timeout failures without false success."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import run_tests as runner


class VerificationEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory(prefix='wefylabs-v6-evidence-test-')
        self.addCleanup(self.temporary.cleanup)
        self.out=Path(self.temporary.name)/'evidence'
        self.output_patch=patch.object(runner,'OUT',self.out);self.output_patch.start();self.addCleanup(self.output_patch.stop)
        self.source={'commit_sha':'synthetic-fixture','source_sha256':'synthetic-source','run_at_utc':'fixture-only'}
        self.identity_patch=patch.object(runner,'source_identity',return_value=self.source)
        self.identity=self.identity_patch.start();self.addCleanup(self.identity_patch.stop)

    def args(self,label,postgres=False):
        return SimpleNamespace(label=label,pattern='synthetic-no-production-cases.py',postgres=postgres,max_seconds=1)

    def process(self,**changes):
        value={'exit_code':0,'parent_timed_out':False,'interrupted':False,
            'owned_process_cleanup_verified':True,'surviving_owned_pids':[],
            'observed_process_count':1,'duration_seconds':0.01}
        value.update(changes);return value

    def child(self,args,process,write_result=True,count=1):
        def execute(*_command,**options):
            options['stdout'].write('partial synthetic child log\n')
            options['stdout'].flush()
            if write_result:
                runner.write_json(self.out/(args.label+'.json'),dict(self.source,
                    tests_run=count,failures=0,errors=0,skipped=0,successful=False,
                    child_successful=True,execution_status='AWAITING_PARENT_VERIFICATION'))
            return process
        return execute

    def read(self,label,suffix='.json'):
        return json.loads((self.out/(label+suffix)).read_text(encoding='utf-8'))

    def invoke(self,args,side_effect):
        with patch.object(runner,'run_owned',side_effect=side_effect), contextlib.redirect_stdout(io.StringIO()):
            return runner.run_parent(args)

    def test_startup_failure_preserves_an_incomplete_result_and_redacts_exception_values(self):
        args=self.args('startup',postgres=True)
        with patch('local_services.start',side_effect=RuntimeError('SENSITIVE_SENTINEL_DO_NOT_EXPORT')), \
                patch.object(runner,'run_owned') as execute, contextlib.redirect_stdout(io.StringIO()):
            code=runner.run_parent(args)
        execute.assert_not_called();self.assertEqual(code,1)
        result=self.read('startup');state=self.read('startup','-invocation.json')
        self.assertFalse(result['successful']);self.assertIsNone(result['tests_run'])
        self.assertEqual(state['execution_status'],'INCOMPLETE_STARTUP_FAILED')
        self.assertEqual(state['exception_type'],'RuntimeError')
        self.assertEqual(state['workdir_cleanup'],'REMOVED')
        for name in ['startup.json','startup-invocation.json','startup.log']:
            self.assertNotIn('SENSITIVE_SENTINEL_DO_NOT_EXPORT',(self.out/name).read_text(encoding='utf-8'))

    def test_deadline_cannot_promote_a_provisional_child_pass_and_keeps_the_log(self):
        args=self.args('deadline')
        code=self.invoke(args,self.child(args,self.process(exit_code=-9,parent_timed_out=True)))
        result=self.read('deadline');state=self.read('deadline','-invocation.json')
        self.assertEqual(code,124);self.assertFalse(result['successful']);self.assertTrue(result['child_successful'])
        self.assertEqual(state['execution_status'],'INCOMPLETE_TIMEOUT')
        self.assertEqual(state['launcher_exit_code'],124);self.assertEqual(state['child_exit_code'],-9)
        self.assertIn('partial synthetic child log',(self.out/'deadline.log').read_text(encoding='utf-8'))

    def test_zero_exit_without_final_test_result_is_not_a_pass(self):
        args=self.args('missing')
        code=self.invoke(args,self.child(args,self.process(),write_result=False))
        result=self.read('missing')
        self.assertEqual(code,1);self.assertFalse(result['successful']);self.assertIsNone(result['tests_run'])
        self.assertEqual(result['execution_status'],'INCOMPLETE_NO_CHILD_RESULT')

    def test_empty_selection_is_not_successful_verification(self):
        args=self.args('empty')
        code=self.invoke(args,self.child(args,self.process(),count=0))
        result=self.read('empty')
        self.assertEqual(code,1);self.assertFalse(result['successful']);self.assertEqual(result['tests_run'],0)
        self.assertEqual(result['execution_status'],'INCOMPLETE_EMPTY_SELECTION')

    def test_invalid_or_contradictory_counts_cannot_be_promoted(self):
        for index,changes in enumerate([{'tests_run':-1},{'tests_run':True},{'errors':1}]):
            with self.subTest(changes=changes):
                args=self.args('invalid-count-'+str(index))
                def execute(*_command,**options):
                    value=dict(tests_run=1,failures=0,errors=0,skipped=0,successful=False,child_successful=True)
                    value.update(changes)
                    runner.write_json(self.out/(args.label+'.json'),value)
                    return self.process()
                self.assertEqual(self.invoke(args,execute),1)
                result=self.read(args.label)
                self.assertFalse(result['successful']);self.assertIsNone(result['tests_run'])
                self.assertEqual(result['execution_status'],'INCOMPLETE_DRIVER_ERROR')

    def test_unknown_child_cleanup_retains_owned_workdir_and_rejects_success(self):
        args=self.args('cleanup')
        code=self.invoke(args,self.child(args,self.process(owned_process_cleanup_verified=False)))
        result=self.read('cleanup');state=self.read('cleanup','-invocation.json')
        folder=Path(state['temporary_workdir'])
        try:
            self.assertEqual(code,1);self.assertFalse(result['successful']);self.assertTrue(folder.exists())
            self.assertEqual(state['execution_status'],'INCOMPLETE_CLEANUP_UNVERIFIED')
            self.assertEqual(state['workdir_cleanup'],'RETAINED_UNVERIFIED_CHILD_CLEANUP')
        finally:
            self.assertEqual(runner.cleanup_workdir(folder,state['run_id'],True),('REMOVED',[]))

    def test_source_change_is_not_silently_treated_as_current_verification(self):
        args=self.args('source')
        self.identity.side_effect=[self.source,dict(self.source,source_sha256='changed-fixture-source')]
        code=self.invoke(args,self.child(args,self.process()))
        self.assertEqual(code,1);self.assertFalse(self.read('source')['successful'])
        self.assertEqual(self.read('source')['execution_status'],'INCOMPLETE_SOURCE_CHANGED')

    def test_parent_only_promotes_nonempty_result_after_verified_exit_and_cleanup(self):
        args=self.args('complete')
        code=self.invoke(args,self.child(args,self.process()))
        result=self.read('complete');state=self.read('complete','-invocation.json')
        self.assertEqual(code,0);self.assertTrue(result['successful']);self.assertTrue(result['child_successful'])
        self.assertEqual(result['execution_status'],'COMPLETED');self.assertEqual(state['workdir_cleanup'],'REMOVED')
        self.assertFalse(Path(state['temporary_workdir']).exists())
