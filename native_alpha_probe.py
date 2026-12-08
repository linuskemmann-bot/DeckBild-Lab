"""Review-only LAB supervisor; validated scalar receipts and durable journal."""
import asyncio
import json
import math
import time
import uuid
from hardware_benchmark import HardwareBenchmark
from native_alpha_probe_package import ARCHIVE_SHA,ARCHIVE_SIZE
from native_alpha_probe_diagnostic import canonical_diagnostic
from native_alpha_contents_fetch import canonical_download
from native_alpha_supervisor_diagnostic import canonical as canonical_supervisor,StderrSignals,summarize
from native_alpha_comparison import canonical as canonical_comparison,failure as comparison_failure,OVERLAY_SHA as REFERENCE_SHA
from native_alpha_specialization import canonical as canonical_specialization,failure as specialization_failure
from native_alpha_stage_profile import canonical as canonical_profile,failure as profile_failure
from native_alpha_next_receipt import CURRENT_SHA,ORDER,canonical as canonical_variant,failure as variant_failure

FAILURES={"nonroot_required","idle_or_memory","amd_pci_missing","payload_invalid","proton_missing",
          "graphics_session_missing","payload_download_failed","control_timeout","control_failed","control_invalid","probe_timeout",
          "probe_failed","probe_invalid","worker_failed","supervisor_failed","cancelled","interrupted"}
COMMON={"schema","status","runtime_approved","physical_game_approved","physical_hardware_attested","archive_sha256"}
def canonical(r):
    if type(r) is not dict or r.get("schema")!="lab-native-alpha-probe-v1" or r.get("archive_sha256")!=ARCHIVE_SHA:
        raise ValueError("identity")
    if any(r.get(k) is not False for k in ("runtime_approved","physical_game_approved","physical_hardware_attested")):raise ValueError("approval")
    if r.get("status")=="failed":
        extra={"failure_code"}|({"diagnostic"} if "diagnostic" in r else set())|({"download_diagnostic"} if "download_diagnostic" in r else set())|({"supervisor_diagnostic"} if "supervisor_diagnostic" in r else set())
        if set(r)!=COMMON|extra or r["failure_code"] not in FAILURES:raise ValueError("failure")
        if "supervisor_diagnostic" in r:
            if r["failure_code"]!="supervisor_failed" or "diagnostic" in r or "download_diagnostic" in r:raise ValueError("supervisor phase")
            return dict(r,supervisor_diagnostic=canonical_supervisor(r["supervisor_diagnostic"]))
        if "download_diagnostic" in r:
            if r["failure_code"]!="payload_download_failed" or "diagnostic" in r:raise ValueError("download diagnostic phase")
            return dict(r,download_diagnostic=canonical_download(r["download_diagnostic"]))
        if "diagnostic" in r:
            d=canonical_diagnostic(r["diagnostic"])
            if not r["failure_code"].startswith(d["phase"]+"_"):raise ValueError("diagnostic phase")
            return dict(r,diagnostic=d)
        return dict(r)
    extra={"adapter","pci_id_corroborated","proton","strategy","model_ms","within_2ms","changed_pixels","mean_rgb_delta","max_rgb_delta","last_reset_bit_exact"}
    if "reference_overlay_sha256" in r:
        extra.add("reference_overlay_sha256")
        if r["reference_overlay_sha256"]==CURRENT_SHA:
            extra.add("variants")
        elif r["reference_overlay_sha256"]==REFERENCE_SHA:
            if "specialization" in r:extra.add("specialization")
            if "stage_profile" in r:extra.add("stage_profile")
        else:raise ValueError("reference identity")
    elif "comparison" in r:extra.add("comparison")
    if r.get("status")!="passed" or set(r)!=COMMON|extra:raise ValueError("schema")
    a=r["adapter"]
    if type(a) is not dict or set(a)!={"vendor","device","software_flag"} or any(type(v) is not int for v in a.values()) or a["vendor"]!=4098 or not 0<a["device"]<=65535 or a["software_flag"]!=0:raise ValueError("adapter")
    if r["pci_id_corroborated"] is not True or r["last_reset_bit_exact"] is not True:raise ValueError("evidence")
    if r["proton"] not in ("ge_10_32","experimental","proton_10") or r["strategy"] not in ("direct","runtime"):raise ValueError("launch")
    cost,mean,maximum=(r[k] for k in ("model_ms","mean_rgb_delta","max_rgb_delta"))
    if any(type(x) not in (float,int) or not math.isfinite(x) or x<=0 for x in (cost,mean,maximum)) or mean>maximum:raise ValueError("metrics")
    if r["within_2ms"] is not (cost<=2) or type(r["changed_pixels"]) is not int or not 0<r["changed_pixels"]<=1280*800:raise ValueError("metrics")
    if "variants" in r:
        v=r["variants"]
        if type(v) is not dict or not set(v)<=set(ORDER):raise ValueError("variant set")
        clean={}
        for k,item in v.items():
            c=canonical_variant(k,item)
            if c["status"]!="failed" and (c["adapter"]!=a or c["reference_model_ms"]!=cost or c["reference_within_2ms"] is not r["within_2ms"]):raise ValueError("variant reference mismatch")
            clean[k]=c
        r=dict(r,variants=clean)
    if "specialization" in r:
        c=canonical_specialization(r["specialization"])
        if c["status"]!="failed" and (c["adapter"]!=a or c["reference_model_ms"]!=cost or c["reference_within_2ms"] is not r["within_2ms"]):raise ValueError("specialization reference mismatch")
        r=dict(r,specialization=c)
    if "stage_profile" in r:
        c=canonical_profile(r["stage_profile"])
        if c["status"]!="failed" and (c["adapter"]!=a or c["reference_model_ms"]!=cost or c["reference_within_2ms"] is not r["within_2ms"]):raise ValueError("profile reference mismatch")
        r=dict(r,stage_profile=c)
    if "comparison" in r:
        c=canonical_comparison(r["comparison"])
        if c["status"]!="failed" and (c["adapter"]!=a or c["baseline_model_ms"]!=cost or c["baseline_within_2ms"] is not r["within_2ms"]):raise ValueError("comparison baseline mismatch")
        return dict(r,comparison=c)
    return dict(r)
class NativeAlphaProbe(HardwareBenchmark):
    CHILD="native_alpha_probe_child.py"
    CAPTURE_WORKER_SIGNALS=True
    TIMEOUT=2450 # up to eight sequential initialized private launches
    def __init__(self,root,user,box=None):
        super().__init__(root,user,None)
        self.box=box;self.pending_receipt=None;self.receipt_key=None;self.run_id=None;self.started=None;self.checkpoint=None
        self.reset_worker_signals()
    def reset_worker_signals(self):
        self.worker_stage='user_guard';self.worker_last_stage='user_guard';self.profiling_started=False;self.current_variant=None;self.worker_entered=False;self.worker_exit=None;self.worker_reason=None;self.worker_stderr=StderrSignals()
    def worker_phase(self,phase):
        self.worker_stage=phase
        if phase in ("user_guard","spawn","startup","preflight","control","probe","comparison"):self.worker_last_stage=phase
    def worker_error(self,exc):
        if isinstance(exc,asyncio.TimeoutError):self.worker_stage='timeout';self.worker_reason='timeout'
        elif self.worker_stage=='spawn':self.worker_reason='permission' if isinstance(exc,PermissionError) else 'missing_file' if isinstance(exc,FileNotFoundError) else 'spawn'
        elif self.worker_stage=='user_guard':self.worker_reason='user_guard'
        if self.process is not None and self.worker_exit is None:self.worker_exit=self.process.returncode
    async def drain_worker_stderr(self,stream):
        try:
            while True:
                chunk=await stream.read(4096)
                if not chunk:break
                self.worker_stderr.feed(chunk)
        finally:self.worker_stderr.clear()
    def failure(self,code):
        return canonical(dict(schema="lab-native-alpha-probe-v1",status="failed",failure_code=code,runtime_approved=False,physical_game_approved=False,physical_hardware_attested=False,archive_sha256=ARCHIVE_SHA))
    def start(self,confirmed,active):
        if confirmed is not True or active:return "close_games"
        if self.task and not self.task.done():return "already_running"
        if self.pending_receipt is not None:return "save_failed"
        if not self.ready():return "package_missing"
        run_id=uuid.uuid4().hex;started=int(time.time())
        if self.box is not None:
            try:
                if len(self.box.pending())>=128:return "outbox_full"
                self.box.begin(run_id,started)
            except (OSError,ValueError):return "save_failed"
        try:
            result=super().start(confirmed,active)
        except Exception:
            # Leave the journal for recovery rather than silently losing it.
            return "save_failed"
        if result=="started":
            self.run_id=run_id;self.started=started;self.receipt_key=None;self.checkpoint=None;self.reset_worker_signals()
        elif self.box is not None:
            try:self.box.clear_active(run_id)
            except (OSError,ValueError):return "save_failed"
        return result
    def persist(self):
        if self.pending_receipt is None or self.box is None:return
        key=self.box.enqueue(self.pending_receipt)
        self.box.clear_active(self.pending_receipt['run_id'])
        self.receipt_key=key;self.pending_receipt=None
    def recover(self):
        if self.box is None:return
        try:
            self.box.recover_active(int(time.time()))
            r,_=self.box.latest()
            if r is not None:
                import hashlib
                self.report=r["result"];self.receipt_key=hashlib.sha256(self.box.encode(r)).hexdigest()
                self.state="complete" if self.report["status"]=="passed" else "failed"
        except (OSError,ValueError,TypeError,KeyError):self.progress="Gespeicherter Bericht konnte nicht gelesen werden."
    def delivery(self):
        if self.pending_receipt is not None:return "save_failed"
        if self.box is None:return "none"
        try:return self.box.delivery(self.receipt_key)
        except (OSError,ValueError,TypeError,KeyError):return "save_failed"
    def finish_receipt(self):
        if self.box is None or self.run_id is None or self.report is None:return
        if self.pending_receipt is None and self.receipt_key is None:
            self.pending_receipt=dict(schema="lab-native-alpha-receipt-v1",run_id=self.run_id,started_unix=self.started,finished_unix=max(self.started,int(time.time())),result=self.report)
        try:self.persist()
        except (OSError,ValueError,TypeError,KeyError):self.progress="Bericht noch nicht dauerhaft gespeichert."
    def status(self):
        value=super().status()
        # HardwareBenchmark sets a terminal state before process-group cleanup.
        # Block all competing work until the task and cleanup really finish.
        if self.task and not self.task.done():value["state"]="running"
        return value
    def ready(self):
        p=self.root/"hardware-review.zip"
        try:return p.is_file() and not p.is_symlink() and p.stat().st_size==ARCHIVE_SIZE
        except OSError:return False
    async def read_result(self):
        p=self.process;report=None
        while True:
            phase=self.worker_stage
            self.worker_phase("stream")
            line=await p.stdout.readline()
            if not line:self.worker_phase(phase);break
            if len(line)>16384:raise ValueError("oversized")
            s=line.decode("utf-8").strip();self.worker_phase(phase)
            if s=="alpha_probe_progress=entered":self.worker_entered=True
            elif s=="alpha_probe_progress=staging":self.worker_phase("preflight");self.progress="Privates Testpaket wird lokal geprüft"
            elif s=="alpha_probe_progress=preflight":self.worker_phase("preflight");self.progress="Isolierter FSR-Kontrolltest"
            elif s=="alpha_probe_progress=control":self.worker_phase("control");self.progress="Isolierter FSR-Kontrolltest"
            elif s=="alpha_probe_progress=probe":self.worker_phase("probe");self.progress="Einzelner V11-Modellframe"
            elif s=="alpha_probe_progress=comparison":self.worker_phase("comparison");self.progress="Isolierter Vergleich mit spezialisiertem V11"
            elif s=="alpha_probe_progress=profiling":self.worker_phase("comparison");self.profiling_started=True;self.progress="Separate GPU-Detailmessung der Fusion"
            elif s.startswith("alpha_probe_progress=variant:"):
                variant=s.partition(":")[2]
                if variant not in ORDER or self.checkpoint is None or self.checkpoint.get("reference_overlay_sha256")!=CURRENT_SHA or variant in self.checkpoint["variants"] or self.current_variant is not None:raise ValueError("variant order")
                self.current_variant=variant;self.worker_phase("comparison");self.progress={"pack_stem":"V11 Pack-Stem Vergleich","tile":"V11 Residual-Tile Vergleich","profile":"GPU-Detailmessung der Spezialisierung"}[variant]
            elif s.startswith("alpha_probe_checkpoint_json="):
                phase=self.worker_stage;self.worker_phase("invalid_receipt")
                if report is not None:raise ValueError("checkpoint order")
                cp=canonical(json.loads(s.partition("=")[2]))
                if cp["status"]!="passed" or "comparison" in cp or "stage_profile" in cp:raise ValueError("invalid checkpoint")
                if cp.get("reference_overlay_sha256")==CURRENT_SHA:
                    if self.checkpoint is None:
                        if cp["variants"]:raise ValueError("first variant checkpoint")
                    elif not self.valid_variant_extension(cp):raise ValueError("variant checkpoint changed")
                    self.current_variant=None
                elif self.checkpoint is None:
                    if "specialization" in cp:raise ValueError("first checkpoint")
                elif ("specialization" in self.checkpoint or "reference_overlay_sha256" not in self.checkpoint or "specialization" not in cp or {k:v for k,v in cp.items() if k!="specialization"}!=self.checkpoint):raise ValueError("checkpoint order or changed reference")
                self.checkpoint=cp;self.worker_phase(phase)
            elif s.startswith("alpha_probe_json="):
                phase=self.worker_stage;self.worker_phase("invalid_receipt")
                if report is not None:raise ValueError("duplicate report")
                report=canonical(json.loads(s.partition("=")[2]));self.worker_phase(phase)
        self.worker_exit=await p.wait()
        if self.worker_exit!=0:self.worker_phase("child_exit");raise ValueError("child failure")
        if report is None:self.worker_phase("no_report");raise ValueError("child report missing")
        if self.checkpoint is not None:
            if self.checkpoint.get("reference_overlay_sha256")==CURRENT_SHA:
                valid=self.valid_variant_extension(report)
            elif "reference_overlay_sha256" in self.checkpoint:
                added=set(report)-set(self.checkpoint)
                valid=bool(added) and added<={"specialization","stage_profile"} and all(report.get(k)==v for k,v in self.checkpoint.items())
                if self.profiling_started:valid=valid and "stage_profile" in added
            else:
                valid="comparison" in report and {k:v for k,v in report.items() if k!="comparison"}==self.checkpoint
            if not valid:self.worker_phase("invalid_receipt");raise ValueError("checkpoint changed")
        self.report=report
        self.progress="Messung beendet" if report["status"]=="passed" else report["failure_code"]
    def valid_variant_extension(self,report):
        cp=self.checkpoint
        if self.current_variant not in ORDER or report.get("reference_overlay_sha256")!=CURRENT_SHA:return False
        if {k:v for k,v in report.items() if k!="variants"}!={k:v for k,v in cp.items() if k!="variants"}:return False
        old,new=cp["variants"],report["variants"]
        return set(new)-set(old)=={self.current_variant} and all(new.get(k)==v for k,v in old.items())
    def interrupted_report(self,code):
        if self.checkpoint is not None:
            if self.checkpoint.get("reference_overlay_sha256")==CURRENT_SHA:
                variants=dict(self.checkpoint["variants"])
                for variant in ORDER:
                    if variant not in variants:variants[variant]=variant_failure(variant,"comparison_interrupted")
                return canonical(dict(self.checkpoint,variants=variants))
            if "reference_overlay_sha256" in self.checkpoint:
                if self.profiling_started or "specialization" in self.checkpoint:return canonical(dict(self.checkpoint,stage_profile=profile_failure("comparison_interrupted")))
                return canonical(dict(self.checkpoint,specialization=specialization_failure("comparison_interrupted")))
            return canonical(dict(self.checkpoint,comparison=comparison_failure("comparison_interrupted")))
        r=self.failure(code)
        if code=="supervisor_failed":return canonical(dict(r,supervisor_diagnostic=summarize(self.worker_stage,self.worker_exit,self.worker_entered,self.worker_stderr,self.worker_reason,self.worker_last_stage)))
        return r
    async def run(self):
        try:
            await super().run()
            if self.report is None:self.report=self.interrupted_report("supervisor_failed")
            if self.report["status"]=="failed":self.state="failed"
        except asyncio.CancelledError:
            self.report=self.interrupted_report("cancelled");self.state="cancelled"
            raise
        except Exception:
            self.worker_phase("cleanup");self.worker_reason="cleanup"
            self.report=self.interrupted_report("supervisor_failed");self.state="failed"
        finally:self.finish_receipt()
    async def stop(self):
        # A task cancelled before its coroutine starts cannot execute finally.
        await super().stop()
        if self.run_id is not None and self.report is None:
            self.report=self.failure("cancelled");self.state="cancelled";self.finish_receipt()
        return self.status()
