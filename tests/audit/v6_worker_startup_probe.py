"""Fresh actual Celery CLI entry with Python network entrypoints observed/denied."""
import json
import runpy
import socket
import sys
from pathlib import Path


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'apps/api'))
    mode=sys.argv[1]
    if mode not in {'worker','beat'}:raise ValueError('Expected worker or beat')
    calls=[]
    def blocked(*args,**kwargs):
        calls.append(True)
        raise PermissionError('Synthetic startup probe denies network access')
    socket.socket.connect=blocked
    socket.socket.connect_ex=blocked
    socket.getaddrinfo=blocked
    arguments=['celery','--app','app.celery_app:celery_app',mode,'--loglevel','ERROR']
    if mode=='worker':arguments+=['--pool','solo','--concurrency','1','--without-gossip','--without-mingle','--without-heartbeat']
    else:arguments+=['--schedule','synthetic-beat-schedule']
    sys.argv=arguments
    guard=False;error_type=None
    try:runpy.run_module('celery',run_name='__main__')
    except BaseException as error:
        guard='RECOVERY_BACKGROUND_UNAVAILABLE' in str(error)
        error_type=type(error).__name__
    print('V6_WORKER_STARTUP_PROBE='+json.dumps({'mode':mode,'guard_error':guard,'error_type':error_type,
        'python_network_entrypoint_calls':len(calls),'scope':'Actual Celery CLI entry in fresh synthetic process; Python network entrypoints blocked; no task execution or native-I/O certification.'}))
    return 0 if guard and not calls else 1


if __name__=='__main__':raise SystemExit(main())
