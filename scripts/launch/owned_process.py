"""Bound a local verification process and stop only its observed child tree."""
import os
import subprocess
import time
from pathlib import Path

import psutil


def alive(pid,created):
    try:
        process=psutil.Process(pid)
        return process if process.create_time()==created and process.is_running() else None
    except (psutil.NoSuchProcess,psutil.ZombieProcess):return None


def run_owned(command,*,cwd,env,stdout,timeout_seconds):
    process=psutil.Popen(command,cwd=cwd,env=env,stdout=stdout,stderr=subprocess.STDOUT,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    observed={process.pid:process.create_time()}
    started=time.monotonic();timed_out=False;interrupted=False
    minimum_free=psutil.virtual_memory().available;peak_rss=0

    def observe():
        nonlocal minimum_free,peak_rss
        try:
            if alive(process.pid,observed[process.pid]):
                for child in process.children(recursive=True):
                    try:observed[child.pid]=child.create_time()
                    except psutil.Error:pass
            sizes=[]
            for pid,created in observed.items():
                child=alive(pid,created)
                if child is not None:
                    try:sizes.append(child.memory_info().rss)
                    except psutil.Error:pass
            peak_rss=max(peak_rss,sum(sizes))
            minimum_free=min(minimum_free,psutil.virtual_memory().available)
        except psutil.Error:pass

    try:
        while process.poll() is None:
            observe()
            if time.monotonic()-started>=timeout_seconds:
                timed_out=True;break
            time.sleep(.25)
    except KeyboardInterrupt:interrupted=True
    finally:
        observe()
        # PID plus birth time, learned only from this root's actual descendants.
        # Processes merely sharing a cwd or executable are never terminated.
        pending=[]
        for pid,created in reversed(list(observed.items())):
            child=alive(pid,created)
            if child is not None:
                try:child.terminate();pending.append(child)
                except psutil.NoSuchProcess:pass
        _,remaining=psutil.wait_procs(pending,timeout=5)
        for child in remaining:
            if alive(child.pid,observed[child.pid]) is not None:
                try:child.kill()
                except psutil.NoSuchProcess:pass
        psutil.wait_procs(remaining,timeout=5)
    survivors=[pid for pid,created in observed.items() if alive(pid,created) is not None]
    return {'exit_code':process.poll(),'parent_timed_out':timed_out,'interrupted':interrupted,
        'duration_seconds':round(time.monotonic()-started,2),'observed_process_count':len(observed),
        'owned_process_cleanup_verified':not survivors,'surviving_owned_pids':survivors,
        'resource_observations':{'total_memory_mb':round(psutil.virtual_memory().total/1024**2),
            'minimum_available_memory_mb':round(minimum_free/1024**2),'peak_observed_tree_rss_mb':round(peak_rss/1024**2),
            'basis':'Periodic process/system samples; correlation only, not a crash cause or benchmark'}}


def processes_using(directory):
    """Detect uncertain cleanup ownership without stopping unrelated processes."""
    directory=Path(directory).resolve();found=[]
    for process in psutil.process_iter(['pid']):
        if process.pid==os.getpid():continue
        try:
            if Path(process.cwd()).resolve().is_relative_to(directory):found.append(process.pid)
        except (psutil.Error,OSError):pass
    return found
