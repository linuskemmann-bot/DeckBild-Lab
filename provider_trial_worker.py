"""Non-root child for isolated copied-binary testing; stdout is a tiny fixed protocol."""
import json,os,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))

def emit(stage):
    print("provider_worker_stage="+stage,flush=True)

def main():
    emit("worker_input")
    raw=sys.stdin.buffer.read(65537)
    if len(raw)>65536:raise ValueError("input limit")
    q=json.loads(raw)
    if type(q) is not dict or set(q)!={"bundle","home","route"}:raise ValueError("input shape")
    home=Path(q["home"]);bundle=Path(q["bundle"])
    if os.geteuid()==0 or home!=Path(os.environ["HOME"]).resolve() or not bundle.is_absolute():
        raise ValueError("worker owner")
    base,steam,exe,strategy,probe,env=q["route"]
    if strategy not in ("direct","runtime") or not all(Path(p).is_absolute() for p in (base,steam,exe,probe)):
        raise ValueError("route shape")
    if type(env) is not dict or any(type(k) is not str or type(v) is not str for k,v in env.items()):
        raise ValueError("environment shape")
    route=(Path(base),Path(steam),Path(exe),strategy,Path(probe),env)
    emit("worker_import")
    if sys.argv[1:]==["--namespace"]:
        from namespace_trial_receipt import canonical
        from fixed_namespace_trial import run_private as run_fixed
    elif not sys.argv[1:]:
        from provider_trial_receipt import canonical
        from fixed_provider_trial import run_fixed
    else:raise ValueError("unknown worker mode")
    from hardware_benchmark_child import active_steam_app,enough_memory
    emit("worker_exception")
    value=canonical(run_fixed(bundle,home,route,lambda:not active_steam_app() and enough_memory()))
    emit("worker_cleanup")
    print("provider_worker_result="+json.dumps(value,separators=(",",":"),allow_nan=False),flush=True)

if __name__=="__main__":
    try:main()
    except Exception:sys.exit(1)
