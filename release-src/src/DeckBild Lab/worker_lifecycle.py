"""Own the measurement worker's private process group, including capture children.
Never enumerate or terminate unrelated Steam/Proton processes.
"""
import asyncio,os,signal

def _signal_group(pid,sig):
    if type(pid) is not int or pid<=1:raise ValueError("invalid worker process group")
    try:os.killpg(pid,sig)
    except ProcessLookupError:pass

def request_worker_stop(p):
    """Ask the owned group to finish; caller keeps draining stdout."""
    if p is not None and p.returncode is None:_signal_group(p.pid,signal.SIGTERM)

async def stop_worker(p):
    if p is None:return
    # The worker is always launched with start_new_session=True. Its children
    # inherit the group; a leader exit must not exempt surviving descendants.
    _signal_group(p.pid,signal.SIGTERM)
    try:await asyncio.wait_for(p.wait(),2)
    except asyncio.TimeoutError:pass
    finally:
        _signal_group(p.pid,signal.SIGKILL)
        await p.wait()

async def start_worker(*args,**kwargs):
    # Cancellation during spawn must not lose ownership of the child process.
    launch=asyncio.create_task(asyncio.create_subprocess_exec(*args,start_new_session=True,**kwargs))
    try:return await asyncio.shield(launch)
    except asyncio.CancelledError:
        try:p=await launch
        except (OSError,ValueError):raise asyncio.CancelledError()
        await stop_worker(p)
        raise
