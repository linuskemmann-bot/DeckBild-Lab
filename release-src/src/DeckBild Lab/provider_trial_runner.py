"""Execute optional test in its own Python interpreter inside the supervised process group.

The parent retains validated compatibility and GPU timings. Only allowlisted
stages and exit codes escape. Never upload stderr, command lines or paths.
"""
import json,os,subprocess,sys,tempfile
from pathlib import Path
from provider_trial_receipt import canonical,result
WORKER_STAGES={"worker_input","worker_import","worker_exception","worker_cleanup"}

def failed(stage,rc=None,private=False):
    if rc is not None and (type(rc) is not int or not -2147483648<=rc<=4294967295):rc=None
    if private:
        from namespace_trial_receipt import result as ns_result,canonical as ns_canonical
        return ns_canonical(ns_result("worker_failed",stage=stage,child_exit=rc))
    return canonical(result("trial_failed",version="auto",diagnostic={
        "mode":"setup","stage":stage,"outer_exit":None,"child_exit":rc}))

def decode(raw,rc,private=False):
    if type(raw) is not bytes or len(raw)>16384:return failed("worker_protocol",rc,private)
    stage="worker_exit";receipts=[]
    for line in raw.splitlines():
        if line.startswith(b"provider_worker_stage="):
            s=line.partition(b"=")[2].decode("ascii",errors="replace")
            if s not in WORKER_STAGES:return failed("worker_protocol",rc,private)
            stage=s
        elif line.startswith(b"provider_worker_result="):
            receipts.append(line.partition(b"=")[2])
    if rc!=0:return failed(stage,rc,private)
    if len(receipts)!=1 or stage!="worker_cleanup":return failed("worker_protocol",rc,private)
    try:
        if private:
            from namespace_trial_receipt import canonical as ns_canonical
            return ns_canonical(json.loads(receipts[0]))
        return canonical(json.loads(receipts[0]))
    except (ValueError,TypeError,KeyError):return failed("worker_protocol",rc,private)

def execute(bundle,home,route,idle,private=False):
    def idle_result():
        if private:
            from namespace_trial_receipt import result as ns_result
            return ns_result("idle_or_memory")
        return result("idle_or_memory",version="auto")
    if not idle():return idle_result()
    base,steam,exe,strategy,probe,env=route
    data=json.dumps({"bundle":str(bundle),"home":str(home),
        "route":[str(base),str(steam),str(exe),strategy,str(probe),env]},separators=(",",":")).encode()
    if len(data)>65536:return failed("worker_input",private=private)
    script=Path(__file__).resolve().with_name("provider_trial_worker.py")
    # Keep the child in the existing isolated benchmark process group. The
    # supervisor revokes that entire group before handing control to gameplay.
    with tempfile.TemporaryFile() as output:
        try:
            p=subprocess.run([sys.executable,"-I","-u",str(script)]+(["--namespace"] if private else []),input=data,
                             stdout=output,stderr=subprocess.DEVNULL,timeout=680,check=False)
        except subprocess.TimeoutExpired:return failed("worker_timeout",private=private)
        except OSError:return failed("worker_exit",private=private)
        output.seek(0)
        raw=output.read(16385)
    if not idle():return idle_result()
    return decode(raw,p.returncode,private)
