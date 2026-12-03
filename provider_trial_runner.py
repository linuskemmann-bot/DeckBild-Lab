"""Execute optional test in its own Python interpreter inside the supervised process group.

The parent retains validated compatibility and GPU timings. Only allowlisted
stages and exit codes escape. Never upload stderr, command lines or paths.
"""
import json,os,subprocess,sys,tempfile
from pathlib import Path
from provider_trial_receipt import canonical,result
WORKER_STAGES={"worker_input","worker_import","worker_exception","worker_cleanup"}

def failed(stage,rc=None):
    if rc is not None and (type(rc) is not int or not -2147483648<=rc<=4294967295):rc=None
    return canonical(result("trial_failed",version="auto",diagnostic={
        "mode":"setup","stage":stage,"outer_exit":None,"child_exit":rc}))

def decode(raw,rc):
    if type(raw) is not bytes or len(raw)>16384:return failed("worker_protocol",rc)
    stage="worker_exit";receipts=[]
    for line in raw.splitlines():
        if line.startswith(b"provider_worker_stage="):
            s=line.partition(b"=")[2].decode("ascii",errors="replace")
            if s not in WORKER_STAGES:return failed("worker_protocol",rc)
            stage=s
        elif line.startswith(b"provider_worker_result="):
            receipts.append(line.partition(b"=")[2])
    if rc!=0:return failed(stage,rc)
    if len(receipts)!=1 or stage!="worker_cleanup":return failed("worker_protocol",rc)
    try:return canonical(json.loads(receipts[0]))
    except (ValueError,TypeError,KeyError):return failed("worker_protocol",rc)

def execute(bundle,home,route,idle):
    if not idle():return result("idle_or_memory",version="auto")
    base,steam,exe,strategy,probe,env=route
    data=json.dumps({"bundle":str(bundle),"home":str(home),
        "route":[str(base),str(steam),str(exe),strategy,str(probe),env]},separators=(",",":")).encode()
    if len(data)>65536:return failed("worker_input")
    script=Path(__file__).resolve().with_name("provider_trial_worker.py")
    # Keep the child in the existing isolated benchmark process group. The
    # supervisor revokes that entire group before handing control to gameplay.
    with tempfile.TemporaryFile() as output:
        try:
            p=subprocess.run([sys.executable,"-I","-u",str(script)],input=data,
                             stdout=output,stderr=subprocess.DEVNULL,timeout=680,check=False)
        except subprocess.TimeoutExpired:return failed("worker_timeout")
        except OSError:return failed("worker_exit")
        output.seek(0)
        raw=output.read(16385)
    if not idle():return result("idle_or_memory",version="auto")
    return decode(raw,p.returncode)
