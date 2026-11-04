"""Local-only Beat lifecycle fixture; original entries checked, one synthetic entry run."""
import json
from celery.schedules import schedule
from kombu import Queue
from app.celery_app import celery_app
celery_app.loader.import_default_modules()
original = celery_app.conf.beat_schedule
missing = sorted({entry['task'] for entry in original.values() if entry['task'] not in celery_app.tasks})
print(json.dumps({'declared_schedules': len(original), 'missing_task_names': missing}), flush=True)
if missing: raise RuntimeError('Scheduled task registration is incomplete')
celery_app.conf.task_queues = tuple(celery_app.conf.task_queues) + (Queue('master_beat_verification'),)
celery_app.conf.beat_schedule = {'local-synthetic-lifecycle': {
    'task': 'app.tasks.queue_workers.process_analytics_event',
    'schedule': schedule(1.0),
    'args': [{'event_id':'evt_master_beat_20261101','organization_id':'40e21c9f-6923-4b22-a1f0-422ff37e82a9','event_type':'MasterBeatLifecycle','payload':{'synthetic':True}}],
    'options': {'queue':'master_beat_verification'},
}}
celery_app.Beat(loglevel='INFO', schedule='/tmp/master-beat-schedule', max_interval=1.0).run()
