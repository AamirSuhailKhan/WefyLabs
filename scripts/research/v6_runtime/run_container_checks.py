"""Current-source checks using an existing pinned local test image.

No pulls/builds, live credentials, provider requests or deployment. The explicit
unit-postgres selection reuses the verified owned synthetic PostgreSQL server.
The selected cached image is a dependency environment, not a current release image.
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

CHILD_CONTEXT=__name__=='__main__' and '--child' in sys.argv
ROOT=Path('/verification/source') if CHILD_CONTEXT else Path(__file__).resolve().parents[3]
if not CHILD_CONTEXT:
    sys.path.insert(0,str(ROOT/'scripts/launch'))
    from evidence_source import source_identity, source_file_names
    from safe_runtime import clean_environment
    from local_services import LABEL

IMAGE='sha256:e79d0547913361538e3bbc9269f1bbcd855f9f7a93161cfb627b7dd8a998fb46'
TESTS=['tests/test_master_sdk_lifecycle.py','tests/test_google_adapter_contract.py',
    '/verification/source/tests/audit/test_v6_model_transport.py',
    '/verification/source/tests/audit/test_v6_model_attempts.py']
# Timeout triage retains the backend snapshot and per-test deadline.
# This selection never substitutes for the backend suite.
TIMEOUT_REGRESSIONS = [
    'tests/test_part32_unit.py::TestHealthEndpointRegistration::test_liveness_route_registered',
    'tests/test_part9_universal_lead_acquisition.py::test_lead_loss_prevention_on_downstream_failure',
    'tests/test_openapi_calendar_contract.py::test_calendar_operation_ids_are_unique',
    'tests/test_master_intake_authority.py::test_rejected_memory_write_cannot_change_canonical_currency_or_budget',
    'tests/test_part33_1_command_center_fix.py::test_expired_trial_broker_can_access_command_center',
    'tests/test_part8_final_integration.py::TestPhaseASystemStartup::test_api_v1_openapi_spec_loads',
    'tests/test_part21_4_2_qualification_extraction.py::TestQualificationExtractionAPI::test_extract_endpoint_success',
    'tests/test_tenant_matrix_security.py::test_proof_12_tenant_a_cannot_access_tenant_b_ai_memory',
    'tests/test_part29_integration.py::test_integration_feedback_updates_interest_status',
    'tests/test_phase9_3_financial_integrity.py::test_phase9_3_financial_guardrails_and_precision',
    'tests/test_part33_1_command_center_fix.py::test_command_center_unauthenticated_returns_401',
    'tests/test_performance_load.py::TestConcurrentLoadBenchmark::test_1000_concurrent_tax_and_currency_calculations',
    'tests/test_performance_load.py::TestConcurrentLoadBenchmark::test_1000_concurrent_lead_normalization_and_phone_masking',
    'tests/test_performance_load.py::TestConcurrentLoadBenchmark::test_1000_concurrent_mixed_workload_simulation',
]
INVENTORY_TESTS=['tests/'+name for name in ['test_part19_inventory.py','test_part19_ai_inventory.py',
    'test_part19_inventory_concurrency.py','test_part19_revenue_integration.py','test_part19_security.py',
    'test_master_build_03_property_intelligence.py','test_master_build_04_property_intelligence.py']]
UNIT_POSTGRES_TESTS=['/verification/source/tests/audit/'+name for name in [
    'test_v6_unit_creation_boundary.py','test_v6_unit_recorded_amounts.py','test_v6_import.py']]
PREDICTIVE_TEST_NAMES=['test_v6_predictive_boundary.py','test_v6_predictive_governance.py',
    'test_v6_predictive_training_truth.py','test_v6_predictive_availability.py',
    'test_v6_predictive_worker_availability.py','test_v6_predictive_audit_truth.py']
PREDICTIVE_POSTGRES_TESTS=['/verification/source/tests/audit/'+name for name in PREDICTIVE_TEST_NAMES]
CONTACT_TEST_NAMES=[*PREDICTIVE_TEST_NAMES,'test_v6_revenue_record_access.py','test_v6_revenue_aggregate_access.py',
    'test_v6_revenue_legacy_scope.py','test_v6_revenue_evidence_availability.py','test_v6_revenue_read_observations.py','test_v6_revenue_outcome_evidence.py','test_v6_revenue_advanced_availability.py']
CONTACT_POSTGRES_TESTS=['/verification/source/tests/audit/'+name for name in CONTACT_TEST_NAMES]
GLOBAL_TEST_NAMES=['test_v6_global_revenue_availability.py','test_v6_fx_precision.py','test_v6_global_health_truth.py','test_v6_provider_placeholder_truth.py']
GLOBAL_POSTGRES_TESTS=['/verification/source/tests/audit/'+name for name in GLOBAL_TEST_NAMES]
IMPORT_TEST_NAMES=['test_v6_import.py','test_v6_import_duplicate_truth.py','test_v6_import_lineage.py','test_v6_csv_observation_policy.py','test_v6_import_effect_observations.py']
IMPORT_POSTGRES_TESTS=['/verification/source/tests/audit/'+name for name in IMPORT_TEST_NAMES]
FOLLOWUP_TEST_NAMES=['test_v6_legacy_followup_preflight.py','test_v6_legacy_dispatch_review.py','test_v6_approval.py',
    'test_v6_task_override_authority.py','test_v6_execution_control_availability.py','test_v6_reengagement_draft_truth.py',
    'test_v6_lifecycle_transition_truth.py','test_v6_legacy_automation_availability.py','test_v6_legacy_contact_control_authority.py',
    'test_v6_consent.py','test_v6_send_fence.py','test_v6_copilot_followup_task_authority.py']
FOLLOWUP_POSTGRES_TESTS=['/verification/source/tests/audit/'+name for name in FOLLOWUP_TEST_NAMES]
SURFACE_TESTS=['/verification/source/tests/audit/test_v6_release_surface.py']
SURFACE_PROFILE_TESTS=[*SURFACE_TESTS,'/verification/source/tests/audit/test_v6_application_profile.py',
    '/verification/source/tests/audit/test_v6_recovery_workspace_authority.py',
    '/verification/source/tests/audit/test_v6_recovery_message_time_truth.py',
    '/verification/source/tests/audit/test_v6_worker_startup_profile.py',
    '/verification/source/tests/audit/test_v6_recovery_lifespan.py',
    '/verification/source/tests/audit/test_v6_settings_list_environment.py',
    '/verification/source/tests/audit/test_v6_recovery_booking_availability.py',
    '/verification/source/tests/audit/test_v6_consent_defaults.py']
POSTGRES_SUITES={'unit-postgres','predictive-postgres','contact-postgres','global-postgres','import-postgres','followup-postgres','surface-postgres'}
OUT=ROOT/'docs/launch/evidence'


def docker(*args,timeout=30):
    return subprocess.run(['docker',*args],capture_output=True,text=True,encoding='utf-8',
        errors='replace',env=clean_environment(),timeout=timeout,check=True).stdout


def cleanup_owned_container(name,run_id):
    """Verify immutable ownership and successful absence; never infer removal."""
    try:
        names=docker('ps','-a','--filter','name=^/'+name+'$','--format','{{.Names}}').splitlines()
        if not names:return True,None
        if names!=[name]:return False,'Unexpected container inventory; cleanup refused'
        observed=json.loads(docker('inspect',name))[0]
        labels=observed['Config']['Labels'];identity=observed['Id']
        if labels.get('wefylabs.v6.workspace')!=LABEL or labels.get('wefylabs.v6.run')!=run_id:
            return False,'Container ownership changed; cleanup refused'
        if len(identity)!=64 or any(c not in '0123456789abcdef' for c in identity):
            return False,'Invalid immutable container identity; cleanup refused'
        docker('rm','--force',identity)
        if docker('ps','-a','--filter','id='+identity,'--format','{{.ID}}').strip():
            return False,'Owned container remains after removal request'
        return True,None
    except (subprocess.CalledProcessError,subprocess.TimeoutExpired,OSError,ValueError,KeyError,IndexError,TypeError,AttributeError) as error:
        return False,'Container cleanup unverified: '+type(error).__name__


@contextmanager
def retained_workspace(run_id):
    """Retain a mounted source if the daemon cannot confirm container absence."""
    folder=Path(tempfile.mkdtemp(prefix='wefylabs-v6-sdk-')).resolve()
    (folder/'ownership.json').write_text(json.dumps({'workspace':str(ROOT.resolve()),'run_id':run_id}),encoding='utf-8')
    yield str(folder)


def cleanup_source_workspace(folder,run_id,absence_verified):
    if not absence_verified:return 'RETAINED_CONTAINER_ABSENCE_UNVERIFIED'
    try:
        target=Path(folder).resolve()
        expected={'workspace':str(ROOT.resolve()),'run_id':run_id}
        if (target.parent!=Path(tempfile.gettempdir()).resolve() or not target.name.startswith('wefylabs-v6-sdk-')
                or json.loads((target/'ownership.json').read_text(encoding='utf-8'))!=expected):
            return 'RETAINED_OWNERSHIP_MISMATCH'
        shutil.rmtree(target)
        return 'REMOVED' if not target.exists() else 'RETAINED_REMOVAL_UNVERIFIED'
    except (OSError,ValueError) as error:
        return 'RETAINED_CLEANUP_ERROR_'+type(error).__name__


def cleanup_source_volume(name,run_id,container_absence_verified):
    if not container_absence_verified:return False,'Source consumers remain unverified'
    try:
        names=docker('volume','ls','--filter','name=^'+name+'$','--format','{{.Name}}').splitlines()
        if not names:return True,None
        if names!=[name]:return False,'Unexpected source volume inventory'
        volume=json.loads(docker('volume','inspect',name))[0]
        if (volume['Labels'].get('wefylabs.v6.workspace')!=LABEL
                or volume['Labels'].get('wefylabs.v6.run')!=run_id):
            return False,'Source volume ownership differs'
        if docker('ps','-aq','--filter','volume='+name):return False,'Source volume still has consumers'
        docker('volume','rm',name)
        absent=not docker('volume','ls','--filter','name=^'+name+'$','--format','{{.Name}}')
        return absent,None if absent else 'Source volume removal unverified'
    except (subprocess.CalledProcessError,subprocess.TimeoutExpired,OSError,ValueError,KeyError,TypeError) as error:
        return False,'Source volume cleanup unverified: '+type(error).__name__


def prepare_source_volume(workspace,run_id):
    """Bulk-copy frozen bytes; the fill container is never started."""
    volume='wefylabs-v6-source-'+run_id
    helper='wefylabs-v6-source-fill-'+run_id[:12]
    docker('volume','create','--label','wefylabs.v6.workspace='+LABEL,
        '--label','wefylabs.v6.run='+run_id,volume)
    observed=json.loads(docker('volume','inspect',volume))[0]
    if (observed['Labels'].get('wefylabs.v6.workspace')!=LABEL
            or observed['Labels'].get('wefylabs.v6.run')!=run_id):
        raise RuntimeError('Source volume ownership differs')
    try:
        docker('create','--name',helper,'--label','wefylabs.v6.workspace='+LABEL,
            '--label','wefylabs.v6.run='+run_id,'--network','none','--no-healthcheck',
            '--mount','type=volume,source='+volume+',target=/verification',
            '--entrypoint','python',IMAGE,'-c','raise SystemExit(0)')
        docker('cp',str(workspace)+'/.' ,helper+':/verification',timeout=120)
        state=json.loads(docker('inspect',helper))[0]['State']
        if state['Running'] or state['StartedAt']!='0001-01-01T00:00:00Z':
            raise RuntimeError('Source fill helper unexpectedly started')
    finally:
        removed,error=cleanup_owned_container(helper,run_id)
        if not removed:raise RuntimeError(error or 'Source fill helper removal unverified')
    return volume


def freeze(destination,suite='sdk'):
    names=source_file_names('apps/api/app')
    names=[name for name in names if name.endswith('.py')]
    names+=['apps/api/app/core/domain/currency_reference_2026_09_17.json',
        'apps/api/requirements.txt','apps/api/requirements.lock.txt','apps/api/requirements-test.txt',
        'apps/api/tests/conftest.py','apps/api/tests/__init__.py',
        'apps/api/tests/test_master_sdk_lifecycle.py','apps/api/tests/test_google_adapter_contract.py',
        'tests/audit/test_v6_model_transport.py','tests/audit/test_v6_model_attempts.py',
        'scripts/launch/safe_runtime.py']
    if suite!='sdk':
        names+=subprocess.check_output(['git','ls-files','-z','apps/api/tests'],cwd=ROOT).decode().rstrip('\0').split('\0')
        names += [name for name in source_file_names('apps/api/tests') if name.endswith('.py')]
        names.append('apps/api/pyproject.toml')
    if suite in {'backend','timeout-regressions'}:
        names+=subprocess.check_output(['git','ls-files','-z','apps/api/alembic'],cwd=ROOT).decode().rstrip('\0').split('\0')
        names += [name for name in source_file_names('apps/api/alembic') if name.endswith('.py')]
        names+=['apps/api/alembic.ini','apps/api/Dockerfile.prod','apps/api/entrypoint.sh','apps/api/Procfile',
            'apps/api/scripts/init_db.py','apps/api/scripts/connection_budget.py',
            '.env.example','apps/api/.env.production.example','apps/web/.env.production.example',
            'render.yaml','.github/workflows/ci.yml']
        names += ['apps/api/scripts/release_migration.py', 'scripts/neon/rehearse.py',
                  'scripts/launch/local_services.py', 'scripts/launch/restore_drill.py',
                  'scripts/launch/evidence_source.py']
    if suite in POSTGRES_SUITES:
        names+=['tests/audit/'+name for name in ['v6_fixtures.py','test_v6_unit_reservations.py',
            'test_v6_unit_creation_boundary.py','test_v6_unit_recorded_amounts.py','test_v6_import.py']]
    if suite=='predictive-postgres':names+=['tests/audit/'+name for name in PREDICTIVE_TEST_NAMES]
    if suite=='contact-postgres':names+=['tests/audit/'+name for name in CONTACT_TEST_NAMES]
    if suite=='global-postgres':names+=['tests/audit/'+name for name in GLOBAL_TEST_NAMES]
    if suite=='import-postgres':names+=['tests/audit/'+name for name in IMPORT_TEST_NAMES]
    if suite=='followup-postgres':names+=['tests/audit/'+name for name in FOLLOWUP_TEST_NAMES]
    if suite=='surface':names+=['tests/audit/test_v6_release_surface.py']
    if suite=='surface-postgres':names+=[name.removeprefix('/verification/source/') for name in SURFACE_PROFILE_TESTS]
    if suite=='surface-postgres':names+=['tests/audit/v6_worker_startup_probe.py']
    manifest={}
    for name in sorted(set(names)):
        original=ROOT/name
        if (Path(name).is_absolute() or '..' in Path(name).parts
                or not original.is_file() or original.is_symlink()
                or not original.resolve().is_relative_to(ROOT.resolve())):
            raise RuntimeError('Required allowlisted source missing: '+name)
        target=destination/name;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(original,target)
        manifest[name]=hashlib.sha256(target.read_bytes()).hexdigest()
    (destination/'source-manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    return hashlib.sha256(json.dumps(manifest,sort_keys=True).encode()).hexdigest(),len(manifest)


# Record every focused phase and only slow/failed phases in full xdist runs.
PHASE_PROBE = """
import gc, json, os, resource, time
from pathlib import Path
import pytest

_started = []
_gc_start = {}
_pauses = []
_sqlite = {}
_current = None

def _collection(phase, info):
    generation = info["generation"]
    if phase == "start":
        _gc_start[generation] = time.monotonic()
    elif generation in _gc_start:
        seconds = time.monotonic() - _gc_start.pop(generation)
        if seconds >= 0.1:
            _pauses.append([generation, round(seconds, 4), info["collected"]])

def _connected(dbapi_connection, connection_record):
    if "aiosqlite" in type(dbapi_connection).__module__:
        _sqlite[id(dbapi_connection)] = _current

def _closed(dbapi_connection, connection_record):
    _sqlite.pop(id(dbapi_connection), None)

def pytest_sessionstart(session):
    if session.config.option.collectonly:
        return
    from sqlalchemy import event
    from sqlalchemy.pool import Pool
    event.listen(Pool, "connect", _connected)
    event.listen(Pool, "close", _closed)
    gc.callbacks.append(_collection)

def pytest_sessionfinish(session):
    if _collection not in gc.callbacks:
        return
    from sqlalchemy import event
    from sqlalchemy.pool import Pool
    gc.callbacks.remove(_collection)
    event.remove(Pool, "connect", _connected)
    event.remove(Pool, "close", _closed)
    if _sqlite:
        target = Path("/verification-results") / "sqlite-open.jsonl"
        with target.open("a") as out:
            out.write(json.dumps(dict(worker=os.getenv("PYTEST_XDIST_WORKER"),
                batch=os.getenv("V11_BATCH"), opened_by=list(_sqlite.values()))) + chr(10))

def pytest_collection_finish(session):
    if session.config.option.collectonly and os.environ.get("V11_BATCH"):
        Path("/tmp/collected.json").write_text(json.dumps([i.nodeid for i in session.items]))

def pytest_runtest_logstart(nodeid, location):
    global _current
    _current = nodeid
    if os.environ.get("V11_BATCH") and "PYTEST_XDIST_WORKER" not in os.environ:
        _started.append(nodeid)

def pytest_terminal_summary(terminalreporter):
    if os.environ.get("V11_BATCH") and "PYTEST_XDIST_WORKER" not in os.environ:
        counts = {k: len(v) for k, v in terminalreporter.stats.items()}
        Path("/tmp/batch-summary.json").write_text(json.dumps([_started, counts]))

@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    pauses = _pauses[:]
    _pauses.clear()
    if os.environ.get("V11_SLOW_PHASES") == "1" and report.duration < 5 and not report.failed:
        return
    worker = os.environ.get("PYTEST_XDIST_WORKER", "serial")
    usage = resource.getrusage(resource.RUSAGE_SELF)
    row = dict(test=item.nodeid, phase=call.when, seconds=round(report.duration, 4),
               batch=os.environ.get("V11_BATCH"),
               end_monotonic=time.monotonic(), end_epoch=time.time(), process_cpu=time.process_time(),
               gc_pauses=pauses, major_faults=usage.ru_majflt, minor_faults=usage.ru_minflt,
               system_cpu=usage.ru_stime, sqlite_open=len(_sqlite),
               peak_rss_kib=usage.ru_maxrss, involuntary_switches=usage.ru_nivcsw,
               outcome=report.outcome)
    with (Path("/verification-results") / ("phase-" + worker + ".jsonl")).open("a") as out:
        out.write(json.dumps(row) + chr(10))
"""


def batch_files(nodeids, count):
    """Keep module fixtures together and give microbenchmarks a fresh interpreter."""
    files = sorted({node.split('::', 1)[0] for node in nodeids})
    benchmark = 'tests/test_performance_load.py'
    if benchmark not in files or len(files) < count + 1:
        raise ValueError('Unexpected backend collection')
    files.remove(benchmark)
    return [[benchmark]] + [files[i::count] for i in range(count)]


def run_batches(arguments, count, xml_path, collection, result):
    """Run the discovered suite once, rejecting any missing or repeated node ID."""
    from collections import Counter
    import xml.etree.ElementTree as ET

    env = dict(os.environ, V11_BATCH='discovery')
    base = [sys.executable, '-m', 'pytest']
    subprocess.run([*base, '--collect-only', '-q', '-p', 'no:cacheprovider',
                    '-p', 'v11_phase_probe'], env=env, check=True, stdout=subprocess.DEVNULL)
    expected = json.loads(Path('/tmp/collected.json').read_text())
    groups = batch_files(expected, count)
    merged = ET.Element('testsuites')
    totals = Counter()
    started = []
    summary = Path('/tmp/batch-summary.json')
    batch_xml = Path('/tmp/batch.xml')
    options = [a for a in arguments if not a.startswith('--junitxml=')]
    statuses = []
    for index, files in enumerate(groups, 1):
        summary.unlink(missing_ok=True)
        batch_xml.unlink(missing_ok=True)
        print(f'Backend batch {index}/{len(groups)} ({len(files)} files)', flush=True)
        run = subprocess.run([*base, *options, '--junitxml='+str(batch_xml), *files],
                             env=dict(env, V11_BATCH=str(index)), check=False)
        ids, stats = json.loads(summary.read_text())
        started.extend(ids)
        totals.update(stats)
        statuses.append(dict(batch=index, started=len(ids), exit_code=run.returncode))
        merged.extend(ET.parse(batch_xml).getroot().findall('testsuite'))
    ET.ElementTree(merged).write(xml_path, encoding='utf-8', xml_declaration=True)
    collection.collected = len(expected)
    collection.outcomes = dict(totals)
    matches = Counter(expected) == Counter(started) and len(set(expected)) == len(expected)
    result['batches'] = dict(runs=statuses, exact_node_coverage=matches,
        missing=len(list((Counter(expected)-Counter(started)).elements())),
        extra=len(list((Counter(started)-Counter(expected)).elements())))
    return int(not matches or any(item['exit_code'] for item in statuses))


def child(suite_name,workers=0,batches=1):
    import asyncio
    import importlib.metadata as metadata
    import platform
    import xml.etree.ElementTree as ET
    sys.path.insert(0,'/verification/source/scripts/launch')
    from safe_runtime import install_guard
    install_guard()
    # xdist/other child interpreters do not inherit Python monkeypatches.
    # Docker denies external networking too, but install before DNS in every
    # inherited interpreter rather than relying on socket failures/timeouts.
    guard=Path('/tmp/offline-python-guard')
    guard.mkdir(exist_ok=True)
    (guard/'sitecustomize.py').write_text(
        "import sys\nsys.path.insert(0,'/verification/source/scripts/launch')\n"
        "from safe_runtime import install_guard\ninstall_guard()\n",encoding='utf-8')
    os.environ['PYTHONPATH']=str(guard)+os.pathsep+os.environ.get('PYTHONPATH','')
    source=Path('/verification/source')
    manifest=json.loads((source/'source-manifest.json').read_text(encoding='utf-8'))
    source_mismatches=[]
    for name,digest in manifest.items():
        relative=Path(name)
        if relative.is_absolute() or '..' in relative.parts:
            source_mismatches.append(name);continue
        path=source/relative
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
            source_mismatches.append(name)
    harness_verified=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()==os.environ['V6_EXPECTED_HARNESS_SHA256']
    expected={}
    for name in ['requirements.lock.txt','requirements-test.txt']:
        for line in (source/'apps/api'/name).read_text().splitlines():
            if line and not line.startswith('#'):
                package,version=line.split('==');expected[package]=version
    installed={}
    for package in expected:
        try:installed[package]=metadata.version(package)
        except metadata.PackageNotFoundError:installed[package]=None
    mismatch={key:{'expected':value,'actual':installed[key]} for key,value in expected.items() if installed[key]!=value}
    result={'python':platform.python_version(),'locked_distributions':len(expected),
        'frozen_source_files_verified':len(manifest),'frozen_source_mismatches':source_mismatches,
        'frozen_harness_verified':harness_verified,
        'versions':installed,'pin_mismatches':mismatch,'native_sdk_checks':[],
        'network':('Verified owned PostgreSQL network namespace; Python external socket/DNS denial'
            if suite_name in POSTGRES_SUITES else 'Docker network none plus Python external socket/DNS denial'),
        'provider_requests':0,'provider_acceptance':'NOT VERIFIED'}
    if mismatch or source_mismatches or not harness_verified or sys.version_info[:2]!=(3,11):
        result['successful']=False
    else:
        async def native():
            from openai import AsyncOpenAI
            from anthropic import AsyncAnthropic
            from google import genai
            from google.genai import types
            for factory,name in [(AsyncOpenAI,'openai'),(AsyncAnthropic,'anthropic')]:
                client=factory(api_key='synthetic-offline-not-a-provider-key',max_retries=0,timeout=25)
                try:
                    endpoint=client.chat.completions if name=='openai' else client.messages
                    assert callable(endpoint.create)
                    assert client.max_retries==0
                    result['native_sdk_checks'].append(name+' constructs with retries disabled and closes')
                finally:await client.close()
            client=genai.Client(api_key='synthetic-offline-not-a-provider-key',vertexai=False,
                http_options=types.HttpOptions(timeout=25000,retry_options=types.HttpRetryOptions(attempts=1)))
            try:
                assert callable(client.aio.chats.create)
                result['native_sdk_checks'].append('google constructs retry configuration and async chat interface and closes')
            finally:
                await client.aio.aclose();client.close()
        asyncio.run(native())
        os.chdir(source/'apps/api')
        sys.path.insert(0,str(source/'apps/api'));sys.path.insert(0,str(source/'tests/audit'))
        import pytest
        class Collection:
            collected=None
            outcomes=None
            def pytest_collection_finish(self,session):self.collected=len(session.items)
            def pytest_terminal_summary(self,terminalreporter):
                self.outcomes={key:len(value) for key,value in terminalreporter.stats.items()}
        collection=Collection()
        selection=(TESTS if suite_name=='sdk' else INVENTORY_TESTS if suite_name=='inventory'
            else TIMEOUT_REGRESSIONS if suite_name=='timeout-regressions'
            else ['tests/test_phase9_3_financial_integrity.py'] if suite_name=='settlement'
            else UNIT_POSTGRES_TESTS if suite_name=='unit-postgres'
            else PREDICTIVE_POSTGRES_TESTS if suite_name=='predictive-postgres'
            else CONTACT_POSTGRES_TESTS if suite_name=='contact-postgres'
            else GLOBAL_POSTGRES_TESTS if suite_name=='global-postgres'
            else IMPORT_POSTGRES_TESTS if suite_name=='import-postgres'
            else FOLLOWUP_POSTGRES_TESTS if suite_name=='followup-postgres'
            else SURFACE_TESTS if suite_name=='surface'
            else SURFACE_PROFILE_TESTS if suite_name=='surface-postgres' else [])
        xml_path='/verification-results/checks.xml'
        arguments=['-q','-p','no:cacheprovider','--tb=short','--timeout=45','--junitxml='+xml_path]
        if suite_name in {'timeout-regressions','backend'}:
            if suite_name=='backend':
                os.environ['V11_SLOW_PHASES']='1'
            (guard/'v11_phase_probe.py').write_text(PHASE_PROBE, encoding='utf-8')
            sys.path.insert(0,str(guard))
            arguments+=['--durations=20' if suite_name=='backend' else '--durations=0','-p','v11_phase_probe']
        if suite_name in {'backend','timeout-regressions'} and workers:
            arguments+=['-n',str(workers),'--dist','loadfile']
        if suite_name=='sdk':arguments+=['-k','not test_complete_safe_live_inference_path_when_authorized']
        code=(run_batches(arguments,batches,xml_path,collection,result) if batches>1 else
              pytest.main([*arguments,*selection],plugins=[collection]))
        if workers:
            result['cgroup']={name:path.read_text().strip() for name in
                ('memory.peak','memory.max','memory.events','memory.swap.peak','cpu.stat','cpu.max')
                if (path:=Path('/sys/fs/cgroup')/name).is_file()}
        suite=ET.parse(xml_path).getroot()
        rows=list(suite.iter('testsuite'))
        result['pytest']={key:sum(int(row.get(key,0)) for row in rows) for key in ['tests','failures','errors','skipped']}
        result['pytest']['exit_code']=int(code)
        result['pytest']['workers']=workers
        result['pytest']['selected_collected_tests']=collection.collected
        result['pytest']['terminal_outcome_counts']=collection.outcomes
        result['pytest']['xml_test_count_includes_subtests']=True  # Legacy suite-count marker.
        result['pytest']['xml_suite_reported_tests']=result['pytest']['tests']
        result['pytest']['xml_testcase_elements']=len(list(suite.iter('testcase')))
        result['pytest']['tests_count_basis']='JUnit suite attributes, which can include subtests; not physical testcase elements.'
        result['skipped_test_reasons']=[{'name':case.get('name'),'class':case.get('classname'),
            'reason':skip.get('message')} for case in suite.iter('testcase') for skip in case.findall('skipped')]
        result['excluded_live_test']='test_complete_safe_live_inference_path_when_authorized' if suite_name=='sdk' else None
        result['successful']=code==0 and result['pytest']['tests']>0 and (suite_name=='backend' or result['pytest']['skipped']==0)
    print('V6_RUNTIME_RESULT='+json.dumps(result),flush=True)
    return 0 if result['successful'] else 1


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--child',action='store_true');parser.add_argument('--label',default='pinned-sdk-offline')
    parser.add_argument('--source-storage',choices=['bind','native-volume'],default='bind')
    parser.add_argument('--batches',type=int,default=1,choices=range(1,13),
                        help='Parallel backend file groups plus a separate benchmark group when >1')
    parser.add_argument('--workers',type=int,choices=[0,1,2],default=0,
        help='Backend or timeout-regression isolated pytest workers; 0 preserves serial execution')
    parser.add_argument('--suite',choices=['sdk','inventory','settlement','timeout-regressions','backend','unit-postgres','predictive-postgres','contact-postgres','global-postgres','import-postgres','followup-postgres','surface','surface-postgres'],default='sdk')
    args=parser.parse_args()
    if args.workers and args.suite not in {'backend','timeout-regressions'}:parser.error('Workers require backend or timeout-regressions')
    if args.batches>1 and (args.suite!='backend' or not args.workers):
        parser.error('Batches require backend workers')
    if args.child:return child(args.suite,args.workers,args.batches)
    if not args.label.replace('-','').replace('_','').isalnum():parser.error('Invalid label')
    OUT.mkdir(parents=True,exist_ok=True);target=OUT/(args.label+'.json')
    if any((OUT/(args.label+suffix)).exists() for suffix in ['.json','-invocation.json','.xml','-source-manifest.json','.log']):
        parser.error('Use a fresh label; prior evidence is retained')
    image=json.loads(docker('image','inspect',IMAGE))[0]
    # Refuse unexpected baked application secrets. Only base/runtime settings
    # observed in this cached image are eligible; values are never printed.
    allowed={'PATH','LANG','GPG_KEY','PYTHON_VERSION','PYTHON_SHA256','PYTHONUNBUFFERED',
        'PYTHONDONTWRITEBYTECODE','ENV','PORT','WORKERS','LOG_LEVEL'}
    if any(item.split('=',1)[0] not in allowed for item in image['Config'].get('Env',[])):
        raise RuntimeError('Unexpected image environment key; refusing execution')
    if image['Id']!=IMAGE:raise RuntimeError('Cached dependency image identity mismatch')
    run_id=uuid.uuid4().hex;name='wefylabs-v6-sdk-'+run_id[:12]
    before=source_identity();result=None;created=False;failure=None
    harness_digest=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    network='none';pg_url=None
    if args.suite in POSTGRES_SUITES:
        from urllib.parse import urlsplit,urlunsplit
        runtime=json.loads((ROOT/'docs/launch/runtime.local.json').read_text(encoding='utf-8'))
        database_target=urlsplit(runtime['database_url'])
        if database_target.hostname!='127.0.0.1' or database_target.path!='/wefylabs_v6':raise RuntimeError('Unexpected local database target')
        # Reuse the exact owned server network namespace, reaching only its
        # loopback5432. No host gateway, port publication or replacement server.
        candidates=[item for item in runtime['containers'] if item.startswith('wefylabs-v6-pg-')]
        if len(candidates)!=1:raise RuntimeError('Expected one existing owned PostgreSQL container')
        pg=json.loads(docker('inspect',candidates[0]))[0]
        if pg['Config']['Labels'].get('wefylabs.v6.workspace')!=LABEL or not pg['State']['Running']:
            raise RuntimeError('PostgreSQL ownership/running check failed')
        network='container:'+pg['Id']
        pg_url=urlunsplit(database_target._replace(netloc=database_target.netloc.rsplit('@',1)[0]+'@127.0.0.1:5432'))
    with retained_workspace(run_id) as temp:
        workspace=Path(temp);source=workspace/'source';results=workspace/'results';results.mkdir()
        digest,count=freeze(source,args.suite)
        shutil.copyfile(source/'source-manifest.json',OUT/(args.label+'-source-manifest.json'))
        shutil.copyfile(Path(__file__),workspace/'probe.py')
        env=clean_environment()
        env['V6_EXPECTED_HARNESS_SHA256']=harness_digest
        entries=['ENV','DATABASE_URL','REDIS_URL','SUPABASE_JWT_SECRET','PYTHONDONTWRITEBYTECODE','PYTHONIOENCODING']
        entries+=['V6_EXPECTED_HARNESS_SHA256']
        if pg_url:
            env.update(DATABASE_URL=pg_url,V6_LOCAL_POSTGRES_ALLOWED='1',DATABASE_USE_NULLPOOL='true')
            entries+=['V6_LOCAL_POSTGRES_ALLOWED','DATABASE_USE_NULLPOOL']
        source_volume='wefylabs-v6-source-'+run_id if args.source_storage=='native-volume' else None
        source_mount=('type=volume,source='+source_volume+',target=/verification,readonly' if source_volume
            else f'type=bind,source={workspace},target=/verification,readonly')
        command=['create','--name',name,'--label','wefylabs.v6.workspace='+LABEL,
            '--label','wefylabs.v6.run='+run_id,'--network',network,'--no-healthcheck','--read-only','--memory',
            # A second full application worker also holds its own ORM and route caches.
            '2560m' if args.suite=='backend' and args.workers==2 else
            '1536m' if args.suite in {'backend','surface-postgres','timeout-regressions'} else '768m',
            '--cpus','2' if args.workers else '1','--pids-limit','128','--cap-drop','ALL','--security-opt','no-new-privileges',
            '--tmpfs','/tmp:rw,noexec,nosuid,size=128m','--mount',source_mount,
            '--mount',f'type=bind,source={results},target=/verification-results',
            '--workdir','/tmp','--entrypoint','python']
        for key in entries:command+=['--env',key]
        command+=['--env','ENV_FILE=/tmp/nonexistent-v6-empty.env',
            '--env','PYTHONPATH=/verification/source/apps/api:/verification/source/tests/audit',
            IMAGE,'/verification/probe.py','--child','--suite',args.suite,'--workers',str(args.workers),
            '--batches',str(args.batches)]
        invocation=OUT/(args.label+'-invocation.json')
        invocation.write_text(json.dumps({'execution_status':'STARTING','source_before':before,
            'suite':args.suite,'batches':args.batches,'cached_dependency_image_id':IMAGE,'container_name':name,
            'run_id':run_id,'workspace_label':LABEL,'temporary_source_path':str(workspace),
            'source_storage':args.source_storage,'source_volume':source_volume,
            'allowlisted_source_manifest_sha256':digest,'allowlisted_source_file_count':count,
            'harness_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'scope':'Owned synthetic verification only; no environment/credential values recorded'},indent=2),encoding='utf-8')
        try:
            if source_volume:prepare_source_volume(workspace,run_id)
            subprocess.run(['docker',*command],capture_output=True,text=True,encoding='utf-8',
                env=env,timeout=30,check=True);created=True
            state=json.loads(invocation.read_text(encoding='utf-8'));state['execution_status']='RUNNING'
            invocation.write_text(json.dumps(state,indent=2),encoding='utf-8')
            process=subprocess.run(['docker','start','--attach',name],capture_output=True,text=True,
                encoding='utf-8',errors='replace',env=env,timeout=7200 if args.suite=='backend' else 600,check=False)
            log=process.stdout+process.stderr
            (OUT/(args.label+'.log')).write_text(log,encoding='utf-8')
            markers=[line for line in process.stdout.splitlines() if line.startswith('V6_RUNTIME_RESULT=')]
            if markers:result=json.loads(markers[-1].split('=',1)[1])
            else:failure='Child did not produce a result; inspect the retained local log'
            if process.returncode:failure=failure or 'Offline child checks failed'
            if args.suite in {'timeout-regressions','backend'} and result:
                open_sqlite=results/'sqlite-open.jsonl'
                result['sqlite_unmatched_connects']=([json.loads(line) for line in open_sqlite.read_text().splitlines()]
                    if open_sqlite.exists() else [])
                profiles={p.stem:[json.loads(line) for line in p.read_text().splitlines()]
                          for p in sorted(results.glob('phase-*.jsonl'))}
                result['phase_profiles']=profiles
                if args.suite=='timeout-regressions' and sum(map(len,profiles.values())) != len(TIMEOUT_REGRESSIONS)*3:
                    failure=failure or 'Incomplete timeout phase profile'
            if (results/'checks.xml').is_file():
                shutil.copyfile(results/'checks.xml',OUT/(args.label+'.xml'))
            elif result and result.get('pytest'):
                failure='Child test XML was not retained'
        except (subprocess.CalledProcessError,subprocess.TimeoutExpired):
            failure='Owned offline container command failed or reached its deadline'
        finally:
            removed,cleanup_error=cleanup_owned_container(name,run_id)
            if cleanup_error:failure=(failure+'; ' if failure else '')+cleanup_error
            helper_removed,helper_error=cleanup_owned_container('wefylabs-v6-source-fill-'+run_id[:12],run_id)
            if helper_error:failure=(failure+'; ' if failure else '')+helper_error
            volume_removed,volume_error=(cleanup_source_volume(source_volume,run_id,removed and helper_removed)
                if source_volume else (True,None))
            if volume_error:failure=(failure+'; ' if failure else '')+volume_error
        source_cleanup=cleanup_source_workspace(workspace,run_id,removed)
        if source_cleanup!='REMOVED':failure=(failure+'; ' if failure else '')+'Temporary source '+source_cleanup
        after=source_identity()
        harness_unchanged=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()==harness_digest
        if not harness_unchanged:failure=(failure+'; ' if failure else '')+'Harness changed during run'
        evidence={'run_at_utc':datetime.now(timezone.utc).isoformat(),'source_before':before,'source_after':after,
            'allowlisted_source_manifest_sha256':digest,'allowlisted_source_file_count':count,
            'cached_dependency_image_id':IMAGE,'harness_sha256':harness_digest,'harness_unchanged':harness_unchanged,
            'source_storage':args.source_storage,'source_fill_helper_removed':helper_removed,
            'owned_source_volume_removed':volume_removed,
            'result':result,'error':failure,'container_creation_acknowledged':created,
            'owned_container_removed':removed,'container_cleanup_error':cleanup_error,
            'temporary_source_cleanup':source_cleanup,'suite':args.suite,
            'scope':('Current allowlisted API source with actual synthetic owned PostgreSQL; no pull/build or provider/account action'
                if pg_url else 'Current allowlisted API source in cached exact dependency image; no pull/build, accounts, requests or database'),
            'limits':['Not a rebuilt release image or full backend/worker acceptance.',
                'Constructor/interface checks and transport/normalization doubles do not prove live provider/model/account availability.'],
            'successful':bool(result and result['successful'] and not failure)}
        target.write_text(json.dumps(evidence,indent=2),encoding='utf-8')
        state=json.loads(invocation.read_text(encoding='utf-8'))
        state.update(execution_status=('COMPLETED' if evidence['successful'] else 'INCOMPLETE'
            if not result or cleanup_error else 'COMPLETED_WITH_FAILURE_OR_LIMIT'),
            result_file=target.name,owned_container_removed=evidence['owned_container_removed'])
        invocation.write_text(json.dumps(state,indent=2),encoding='utf-8')
        print(json.dumps({'successful':evidence['successful'],'result':str(target),'error':failure,
            'pytest':result.get('pytest') if result else None},indent=2))
        return 0 if evidence['successful'] else 1


if __name__=='__main__':raise SystemExit(main())
