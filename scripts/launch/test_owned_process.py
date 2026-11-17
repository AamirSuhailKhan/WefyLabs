"""Real disposable child/grandchild lifecycle; no app/provider/network calls."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import psutil
from owned_process import run_owned
from safe_runtime import clean_environment


class OwnedProcessTests(unittest.TestCase):
    def test_normal_exit_preserves_status_and_closes_the_tree(self):
        with tempfile.TemporaryDirectory(prefix='wefylabs-v6-process-test-') as temp:
            with (Path(temp)/'child.log').open('w') as output:
                result=run_owned([sys.executable,'-c','print("synthetic")'],cwd=temp,
                    env=clean_environment(),stdout=output,timeout_seconds=10)
            self.assertEqual(result['exit_code'],0)
            self.assertFalse(result['parent_timed_out'])
            self.assertTrue(result['owned_process_cleanup_verified'])

    def test_deadline_stops_observed_grandchild_without_stopping_a_sibling(self):
        with tempfile.TemporaryDirectory(prefix='wefylabs-v6-process-test-') as temp:
            sibling=subprocess.Popen([sys.executable,'-c','import time;time.sleep(120)'],cwd=temp,
                env=clean_environment(),creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
            try:
                code="import json,subprocess,sys,time;from pathlib import Path;p=subprocess.Popen([sys.executable,'-c','import time;time.sleep(120)']);Path('grandchild.json').write_text(json.dumps({'pid':p.pid}));time.sleep(120)"
                with (Path(temp)/'child.log').open('w') as output:
                    result=run_owned([sys.executable,'-c',code],cwd=temp,env=clean_environment(),
                        stdout=output,timeout_seconds=3)
                grandchild=json.loads((Path(temp)/'grandchild.json').read_text())['pid']
                self.assertTrue(result['parent_timed_out'])
                self.assertTrue(result['owned_process_cleanup_verified'])
                self.assertGreaterEqual(result['observed_process_count'],2)
                self.assertFalse(psutil.pid_exists(grandchild))
                self.assertIsNone(sibling.poll(),'A process sharing cwd is not an owned descendant.')
            finally:
                sibling.terminate();sibling.wait(timeout=10)


if __name__=='__main__':unittest.main(verbosity=2)
