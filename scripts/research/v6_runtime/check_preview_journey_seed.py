"""Isolate owned synthetic fixture seeding without a frontend build or browser."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

from preview_api_runtime import ROOT, OwnedPreviewApi, clean_environment
from preview_journey_fixture import seed_journey_fixture

ROLLBACK_CHECK = r'''
import asyncio,json,sys,uuid
from sqlalchemy import select,func,text
import app.models
from app.database import AsyncSessionLocal,engine
from app.models.organization import Organization
from app.models.broker import Broker
from app.models.user import User
from app.models.lead import Lead
from app.models.calendar_models import SchedulingMeeting
payload=json.load(sys.stdin)
async def check():
    result={}
    async with AsyncSessionLocal.begin() as db:
        await db.execute(text('SET TRANSACTION READ ONLY'))
        assert await db.scalar(text('SHOW transaction_read_only'))=='on'
        for label,ids in payload.items():
            result[label]={}
            for model,key,as_uuid in [(Organization,'org_ids',True),(Broker,'actor_ids',True),
                    (User,'actor_ids',True),(Lead,'lead_ids',True),(SchedulingMeeting,'past_visit_ids',False)]:
                values=ids.get(key,[])
                if as_uuid:values=[uuid.UUID(value) for value in values]
                result[label][model.__tablename__]=await db.scalar(select(func.count()).select_from(model).where(model.id.in_(values)))
    await engine.dispose()
    return result
print('ROLLBACK_CHECK_RESULT='+json.dumps(asyncio.run(check())))
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build-label', required=True)
    parser.add_argument('--label', required=True)
    parser.add_argument('--verify-failed-label', nargs='*', default=[])
    args = parser.parse_args()
    for value in [args.label, args.build_label, *args.verify_failed_label]:
        if not value.replace('-', '').replace('_', '').isalnum():
            parser.error('Invalid label')
    base = ROOT / 'docs/launch/evidence'
    output = base / (args.label + '.json')
    if output.exists():
        parser.error('Retain evidence; use a fresh label')
    build = json.loads((base / (args.build_label + '.json')).read_text(encoding='utf-8'))
    assert build['successful'] and build['committed_blob_bytes_verified']
    runtime = OwnedPreviewApi(build['image_id'])
    result = {'successful': False, 'runtime_observations': runtime.observed,
              'fixture_checker_sha256': hashlib.sha256(Path(__file__).with_name('preview_journey_fixture.py').read_bytes()).hexdigest(),
              'checker_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    def save():
        output.write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')
    def allocated(value):
        result['allocated_fixture_ids'] = value
        save()
    save()
    try:
        runtime.start()
        _, public = seed_journey_fixture(runtime, on_allocated=allocated, past_visit=True)
        result['synthetic_fixture'] = public
        if args.verify_failed_label:
            journals = {}
            for label in args.verify_failed_label:
                file = base / (label+'-invocation.json')
                if not file.exists():
                    file = base / (label+'.json')
                previous = json.loads(file.read_text(encoding='utf-8'))
                assert previous['successful'] is False
                journals[label] = previous['allocated_fixture_ids']
            process = subprocess.run(['docker', 'exec', '-i', runtime.name, 'python', '-c', ROLLBACK_CHECK],
                input=json.dumps(journals), env=clean_environment(), capture_output=True,
                text=True, encoding='utf-8', errors='replace', timeout=60)
            markers = [line.split('=',1)[1] for line in process.stdout.splitlines()
                       if line.startswith('ROLLBACK_CHECK_RESULT=')]
            assert process.returncode == 0 and len(markers) == 1
            result['failed_fixture_read_only_counts'] = json.loads(markers[0])
            assert all(value == 0 for counts in result['failed_fixture_read_only_counts'].values()
                       for value in counts.values())
        result['successful'] = True
    except Exception as error:
        result['error_type'] = type(error).__name__
    finally:
        result['runtime_cleanup'] = runtime.stop()
        result['successful'] = result['successful'] and result['runtime_cleanup']['successful']
        save()
    print(json.dumps({'successful': result['successful'],
                      'fixture_failure': runtime.observed.get('fixture_seed_failure'),
                      'cleanup': result['runtime_cleanup'], 'evidence': output.name}))
    return 0 if result['successful'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
