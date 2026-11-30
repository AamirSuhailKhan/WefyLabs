"""Daemon loss must preserve source/evidence and cannot certify cleanup."""
import importlib.util
import json
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('v6_cleanup_probe',ROOT/'scripts/research/v6_runtime/run_container_checks.py')
probe=importlib.util.module_from_spec(spec);spec.loader.exec_module(probe)


class RuntimeCleanupTests(unittest.TestCase):
    name='wefylabs-v6-sdk-synthetic-cleanup'
    run_id='synthetic-test-run'
    identity='a'*64

    def info(self,run=None):
        return json.dumps([{'Id':self.identity,'Config':{'Labels':{
            'wefylabs.v6.workspace':probe.LABEL,'wefylabs.v6.run':run or self.run_id}}}])

    def test_unresponsive_daemon_is_not_successful_cleanup(self):
        with patch.object(probe,'docker',side_effect=subprocess.TimeoutExpired(['docker','ps'],1)) as docker:
            removed,error=probe.cleanup_owned_container(self.name,self.run_id)
        self.assertFalse(removed);self.assertIn('TimeoutExpired',error)
        self.assertFalse(any(call.args[0]=='rm' for call in docker.call_args_list))

    def test_changed_ownership_refuses_removal(self):
        with patch.object(probe,'docker',side_effect=[self.name,self.info('other-run')]) as docker:
            removed,error=probe.cleanup_owned_container(self.name,self.run_id)
        self.assertFalse(removed);self.assertIn('ownership changed',error)
        self.assertFalse(any(call.args[0]=='rm' for call in docker.call_args_list))

    def test_removal_uses_observed_immutable_id_and_verifies_absence(self):
        with patch.object(probe,'docker',side_effect=[self.name,self.info(),'','']) as docker:
            removed,error=probe.cleanup_owned_container(self.name,self.run_id)
        self.assertTrue(removed);self.assertIsNone(error)
        self.assertIn(('rm','--force',self.identity),[call.args for call in docker.call_args_list])
        self.assertEqual(docker.call_args.args,('ps','-a','--filter','id='+self.identity,'--format','{{.ID}}'))

    def test_removal_acknowledgement_is_insufficient_when_container_remains(self):
        with patch.object(probe,'docker',side_effect=[self.name,self.info(),'',self.identity]):
            removed,error=probe.cleanup_owned_container(self.name,self.run_id)
        self.assertFalse(removed);self.assertIn('remains',error)

    def test_mounted_source_is_retained_until_container_absence_is_verified(self):
        with probe.retained_workspace(self.run_id) as folder:
            self.assertEqual(probe.cleanup_source_workspace(folder,self.run_id,False),'RETAINED_CONTAINER_ABSENCE_UNVERIFIED')
            self.assertTrue(Path(folder).is_dir())
            self.assertEqual(probe.cleanup_source_workspace(folder,self.run_id,True),'REMOVED')
            self.assertFalse(Path(folder).exists())

    def test_source_ownership_mismatch_does_not_delete_a_directory(self):
        with probe.retained_workspace(self.run_id) as folder:
            try:
                self.assertEqual(probe.cleanup_source_workspace(folder,'other-run',True),'RETAINED_OWNERSHIP_MISMATCH')
                self.assertTrue(Path(folder).is_dir())
            finally:self.assertEqual(probe.cleanup_source_workspace(folder,self.run_id,True),'REMOVED')
