import asyncio,os,sys,unittest
from pathlib import Path
from unittest.mock import patch
from worker_lifecycle import start_worker,stop_worker
class WorkerLifecycle(unittest.IsolatedAsyncioTestCase):
    async def test_group_cleanup(self):
        child="import time; time.sleep(120)"
        parent="import subprocess,sys,time; p=subprocess.Popen([sys.executable,'-c',"+repr(child)+"]); print(p.pid,flush=True); time.sleep(120)"
        p=await start_worker(sys.executable,"-c",parent,stdout=asyncio.subprocess.PIPE)
        try:
            child_pid=int(await asyncio.wait_for(p.stdout.readline(),5))
            self.assertEqual(os.getpgid(child_pid),p.pid)
        finally:await stop_worker(p)
        self.assertIsNotNone(p.returncode)
        for _ in range(50):
            try:state=Path("/proc",str(child_pid),"stat").read_text().rsplit(")",1)[1].split()[0]
            except FileNotFoundError:break
            if state=="Z":break
            await asyncio.sleep(.02)
        else:self.fail("capture child still running")
    async def test_cancelled_spawn_is_owned(self):
        real=asyncio.create_subprocess_exec
        started=asyncio.Event();release=asyncio.Event();created=[]
        async def delayed(*a,**kw):
            started.set();await release.wait();p=await real(*a,**kw);created.append(p);return p
        with patch("worker_lifecycle.asyncio.create_subprocess_exec",side_effect=delayed):
            t=asyncio.create_task(start_worker(sys.executable,"-c","import time; time.sleep(120)"))
            await started.wait();t.cancel();release.set()
            with self.assertRaises(asyncio.CancelledError):await t
        self.assertEqual(len(created),1)
        self.assertIsNotNone(created[0].returncode)
