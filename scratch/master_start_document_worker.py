"""Isolated real production parser worker; no control/Beat or other consumers."""
from app.celery_app import celery_app

celery_app.conf.worker_enable_remote_control = False
celery_app.conf.worker_prefetch_multiplier = 1
celery_app.worker_main([
    'worker', '--loglevel=INFO', '--pool=solo', '--concurrency=1',
    '--queues=master_document_parser_verification', '--hostname=master-document-parser@%h',
    '--without-gossip', '--without-mingle', '--without-heartbeat',
])
