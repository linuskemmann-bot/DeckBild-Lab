"""Non-root native alpha probe; private prefixes, no game injection or network."""
import importlib.util
import json
import os
from pathlib import Path
import pwd
import shutil
import subprocess
import sys
import tempfile
import time

if __name__=="__main__":print("alpha_probe_progress=entered",flush=True)
sys.path.insert(0,str(Path(__file__).resolve().parent))
from native_alpha_probe_package import stage,ARCHIVE_SHA
from hardware_benchmark_child import active_steam_app,enough_memory
from fsr_launch_matrix import candidates,context,win,init_command,launch,stage_run,full_launch
from fsr_preflight import stage_probe
from fsr_diagnostics import sample as sample_fsr
from fsr_graphics_env import graphics_env
from native_alpha_probe_diagnostic import diagnose
from native_alpha_comparison import stage_fused,OVERLAY_SHA as REFERENCE_SHA
from native_alpha_specialization import compare_after_reference
from native_alpha_stage_profile import profile_after_reference

def idle():
    return not active_steam_app() and enough_memory()
def fail(code,diagnostic=None):
    report={"schema":"lab-native-alpha-probe-v1","status":"failed","failure_code":code,
          "runtime_approved":False,"physical_game_approved":False,"physical_hardware_attested":False,
          "archive_sha256":ARCHIVE_SHA}
    if diagnostic is not None:report["diagnostic"]=diagnostic
    print("alpha_probe_json="+json.dumps(report,allow_nan=False,separators=(",",":")),flush=True)
def amd_devices():
    ids=set()
    for path in Path("/sys/bus/pci/devices").glob("*"):
        try:
            if (path/"vendor").read_text().strip()=="0x1002" and (path/"class").read_text().strip().startswith("0x03"):
                ids.add(int((path/"device").read_text().strip(),16))
        except (OSError,ValueError):continue
    return ids
def run_mode(root,package,mode,steam,exe,strategy,env):
    # A fresh Windows prefix and independent, hash-verified wrapper per mode.
    # This is the same receipt transport used by the passing physical FSR test.
    target=root/mode;shutil.copytree(package/"fixture",target)
    control=target/"launcher";control.mkdir(mode=0o700)
    probe=control/"fsr-preflight.exe"
    stage_probe(Path(__file__).resolve().with_name("fsr-preflight.exe"),probe)
    e=context(target,steam,exe,strategy,env)
    e.update(STEAM_COMPAT_INSTALL_PATH=str(target),WINEDLLOVERRIDES="dxgi,d3d12,d3d12core=n",
             DECKBILD_REALISM_SUBMIT_OBSERVE="0",DECKBILD_REALISM_LIVE_READBACK="0")
    log=target/"stdout.log"
    # Initialize using the established hello verb before executing any native
    # DLL; no direct native caller launch on a partially initialized prefix.
    rc=launch(init_command(steam,exe,strategy,probe),control,e,control/"init.log",80)
    if rc!=0:
        log.write_bytes(sample_fsr(control/"init.log"))
        return -124 if rc==-124 else -125 if rc is None else rc
    hello=stage_run(control,steam,exe,strategy,probe,e,"hello")
    if not hello["passed"]:
        log.write_bytes(sample_fsr(control/"hello.receipt")+b"\n"+sample_fsr(control/"hello.log"))
        return -124 if hello.get("exit")==-124 else -125
    args=[win(target/"alpha-native-owner.exe"),win(target/"amd_fidelityfx_loader_dx12.dll"),win(target/"out"),"853","533","1280","800",mode]
    # The wrapper starts the actual PE with CreateProcessW and a fresh output
    # file. The child exit is independent of the outer Proton exit.
    rc,raw,actual=full_launch(control,steam,exe,strategy,probe,e,args,log)
    log.write_bytes(raw)
    if rc==-124 or actual==24:return -124
    if rc!=0:return -125 if rc is None else rc
    if actual is None:return -125
    return actual
def main():
    if os.geteuid()==0 or len(sys.argv)!=2:return fail("nonroot_required")
    if not idle():return fail("idle_or_memory")
    user=pwd.getpwuid(os.geteuid());home=Path(user.pw_dir).resolve()
    devices=amd_devices()
    if not devices:return fail("amd_pci_missing")
    with tempfile.TemporaryDirectory(prefix=".deckbild-native-alpha-",dir=home) as tmp:
        root=Path(tmp);package=root/"package"
        print("alpha_probe_progress=staging",flush=True)
        try:
            stage(Path(sys.argv[1])/"hardware-review.zip",package)
            spec=importlib.util.spec_from_file_location("native_alpha_verify",package/"verify-alpha-native-hardware-probe.py")
            verify=importlib.util.module_from_spec(spec);spec.loader.exec_module(verify)
            base=package
            overlay=Path(sys.argv[1])/"fused-overlay.zip"
            reference_fused=overlay.exists() or overlay.is_symlink()
            if reference_fused:
                package=root/"fused-package"
                stage_fused(overlay,base,package)
        except Exception:return fail("payload_invalid")
        print("alpha_probe_progress=preflight",flush=True)
        env={"HOME":str(home),"USER":user.pw_name,"LOGNAME":user.pw_name,"PATH":"/usr/bin:/bin","LANG":"C.UTF-8"}
        runtime=Path("/run/user")/str(user.pw_uid)
        if runtime.is_dir() and runtime.stat().st_uid==user.pw_uid:env["XDG_RUNTIME_DIR"]=str(runtime)
        # One selected Proton, native graphics environment, independent control first.
        # No retries of an active model frame. Retry a control only on a later
        # explicitly started session; never race a possibly surviving Wine process.
        route=next(iter(candidates(home)),None)
        if route is None:return fail("proton_missing")
        kind,steam,exe=route
        local,g=graphics_env(env,steam,home,user.pw_uid)
        # Actual device report 8af5789: GE-Proton10-32/direct passed
        # D3D12 + FSR 3.1.6 even without DISPLAY/WAYLAND. The fixture
        # is offscreen. Missing display variables are not a failure.
        strategy="direct"
        def diagnostic(mode,rc):
            return diagnose(root/mode/"stdout.log",mode,kind,strategy,rc,g)
        if not idle():return fail("idle_or_memory")
        print("alpha_probe_progress=control",flush=True)
        rc=run_mode(root,package,"bypass",steam,exe,strategy,local)
        if rc!=0:return fail("control_timeout" if rc==-124 else "control_failed",diagnostic("bypass",rc))
        try:
            adapter,_=verify.receipts(root/"bypass/stdout.log","bypass")
            if adapter["device"] not in devices:raise ValueError("adapter not corroborated by PCI")
            for i in range(3):verify.read_frame(root/"bypass"/f"out-{i}.f32")
        except Exception:return fail("control_invalid",diagnostic("bypass",0))
        if not idle():return fail("idle_or_memory")
        print("alpha_probe_progress=probe",flush=True)
        rc=run_mode(root,package,"probe",steam,exe,strategy,local)
        if rc!=0:return fail("probe_timeout" if rc==-124 else "probe_failed",diagnostic("probe",rc))
        if not idle():return fail("idle_or_memory")
        try:
            r=verify.verify(root)
            if r["adapters"]["probe"]!=adapter:raise ValueError("adapter changed")
            report={"schema":"lab-native-alpha-probe-v1","status":"passed","runtime_approved":False,
                    "physical_game_approved":False,"physical_hardware_attested":False,"archive_sha256":ARCHIVE_SHA,
                    "adapter":adapter,"pci_id_corroborated":True,"proton":kind,"strategy":strategy,
                    "model_ms":r["model_ms"],"within_2ms":r["within_2ms"],"changed_pixels":r["changed_pixels"],
                    "mean_rgb_delta":r["mean_rgb_delta"],"max_rgb_delta":r["max_rgb_delta"],"last_reset_bit_exact":r["last_reset_bit_exact"]}
        except Exception:return fail("probe_invalid",diagnostic("probe",0))
        if reference_fused:
            report["reference_overlay_sha256"]=REFERENCE_SHA
            candidate=Path(sys.argv[1])/"specialization-overlay.zip"
            profile=Path(sys.argv[1])/"stage-timing-overlay.zip"
            has_candidate=candidate.exists() or candidate.is_symlink()
            has_profile=profile.exists() or profile.is_symlink()
            if has_candidate or has_profile:
                print("alpha_probe_checkpoint_json="+json.dumps(report,allow_nan=False,separators=(",",":")),flush=True)
            if has_candidate:
                print("alpha_probe_progress=comparison",flush=True)
                report["specialization"]=compare_after_reference(root,base,package,candidate,verify,r,devices,idle,run_mode,steam,exe,strategy,local)
            if has_profile:
                if has_candidate:
                    print("alpha_probe_checkpoint_json="+json.dumps(report,allow_nan=False,separators=(",",":")),flush=True)
                print("alpha_probe_progress=profiling",flush=True)
                report["stage_profile"]=profile_after_reference(root,base,package,profile,verify,r,devices,idle,run_mode,steam,exe,strategy,local)
    # Only small fixed scalar fields, no paths/raw logs/frames. No upload here.
    print("alpha_probe_json="+json.dumps(report,allow_nan=False,separators=(",",":")),flush=True)
if __name__=="__main__":
    try:main()
    except Exception:fail("worker_failed")
