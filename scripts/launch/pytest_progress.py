"""Per-worker metadata-only checkpoints survive a killed pytest worker."""
import json
import os
from datetime import UTC,datetime
from pathlib import Path


def checkpoint(event,nodeid,**extra):
    prefix=os.environ.get('V6_PYTEST_PROGRESS')
    if not prefix:return
    worker=os.environ.get('PYTEST_XDIST_WORKER','controller')
    if worker!='controller' and not (worker.startswith('gw') and worker[2:].isdigit()):return
    path=Path(prefix+'-'+worker+'.log')
    with path.open('a',encoding='utf-8') as output:
        output.write(json.dumps({'event':event,'nodeid':nodeid,'worker':worker,
            'at_utc':datetime.now(UTC).isoformat(),**extra})+'\n')


def pytest_runtest_logstart(nodeid,location):checkpoint('start',nodeid)
def pytest_runtest_logfinish(nodeid,location):checkpoint('finish',nodeid)
def pytest_runtest_logreport(report):checkpoint('report',report.nodeid,phase=report.when,outcome=report.outcome)
