"""Fresh CLI/HTTP startup with selected Python network entrypoints denied."""
import asyncio
import json
import runpy
import socket
import sys
from pathlib import Path


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'apps/api'))
    mode=sys.argv[1]
    if mode not in {'worker','beat','http-lifespan'}:raise ValueError('Expected startup mode')
    # Initialize only the standard library loop before tracing application startup.
    loop=asyncio.new_event_loop() if mode=='http-lifespan' else None
    if loop is not None:asyncio.set_event_loop(loop)
    calls=[]
    def blocked(*args,**kwargs):
        calls.append(True)
        raise PermissionError('Synthetic startup probe denies network access')
    socket.socket.connect=blocked
    socket.socket.connect_ex=blocked
    socket.getaddrinfo=blocked
    if mode!='http-lifespan':
        arguments=['celery','--app','app.celery_app:celery_app',mode,'--loglevel','ERROR']
        if mode=='worker':arguments+=['--pool','solo','--concurrency','1','--without-gossip','--without-mingle','--without-heartbeat']
        else:arguments+=['--schedule','synthetic-beat-schedule']
        sys.argv=arguments
    guard=False;error_type=None
    details={}
    try:
        if mode=='http-lifespan':
            import app.main as application
            from app.infrastructure.events.event_bus import event_bus
            from app.modules.communication.channel_manager import manager
            def subscribers():
                return (tuple(sorted((str(topic),tuple(map(id,handlers))) for topic,handlers in event_bus._handlers.items())),
                    tuple(map(id,event_bus._wildcard_handlers)))
            before=subscribers();before_manager=manager._channel_manager_instance
            details.update(profile=application.APPLICATION_PROFILE,
                initial_handler_count=sum(len(handlers) for handlers in event_bus._handlers.values())+len(event_bus._wildcard_handlers),
                initial_channel_manager_present=before_manager is not None)
            async def startup():
                async with application.lifespan(application.app):details['lifespan_entered']=True
                details['lifespan_exited']=True
            loop.run_until_complete(startup())
            details.update(subscribers_unchanged=before==subscribers(),channel_manager_unchanged=before_manager is manager._channel_manager_instance)
        else:runpy.run_module('celery',run_name='__main__')
    except BaseException as error:
        guard='RECOVERY_BACKGROUND_UNAVAILABLE' in str(error)
        error_type=type(error).__name__
    finally:
        if loop is not None:loop.close()
    success=(details.get('lifespan_exited') and details.get('subscribers_unchanged') and details.get('channel_manager_unchanged') and not error_type) if mode=='http-lifespan' else guard
    print('V6_WORKER_STARTUP_PROBE='+json.dumps({'mode':mode,'guard_error':guard,'error_type':error_type,**details,
        'python_network_entrypoint_calls':len(calls),'scope':'Fresh actual Celery CLI or actual HTTP lifespan; connect/connect_ex/getaddrinfo observed/denied after standard-loop creation. No provider/native-I/O certification.'}))
    return 0 if success and not calls else 1


if __name__=='__main__':raise SystemExit(main())
