"""Review-only LAB supervisor; scalar receipts, no upload integration."""
import json
import math
from hardware_benchmark import HardwareBenchmark
from native_alpha_probe_package import ARCHIVE_SHA,ARCHIVE_SIZE

FAILURES={"nonroot_required","idle_or_memory","amd_pci_missing","payload_invalid","proton_missing",
          "graphics_session_missing","control_timeout","control_failed","control_invalid","probe_timeout",
          "probe_failed","probe_invalid","worker_failed"}
COMMON={"schema","status","runtime_approved","physical_game_approved","physical_hardware_attested","archive_sha256"}
def canonical(r):
    if type(r) is not dict or r.get("schema")!="lab-native-alpha-probe-v1" or r.get("archive_sha256")!=ARCHIVE_SHA:
        raise ValueError("identity")
    if any(r.get(k) is not False for k in ("runtime_approved","physical_game_approved","physical_hardware_attested")):raise ValueError("approval")
    if r.get("status")=="failed":
        if set(r)!=COMMON|{"failure_code"} or r["failure_code"] not in FAILURES:raise ValueError("failure")
        return dict(r)
    extra={"adapter","pci_id_corroborated","proton","strategy","model_ms","within_2ms","changed_pixels","mean_rgb_delta","max_rgb_delta","last_reset_bit_exact"}
    if r.get("status")!="passed" or set(r)!=COMMON|extra:raise ValueError("schema")
    a=r["adapter"]
    if type(a) is not dict or set(a)!={"vendor","device","software_flag"} or any(type(v) is not int for v in a.values()) or a["vendor"]!=4098 or not 0<a["device"]<=65535 or a["software_flag"]!=0:raise ValueError("adapter")
    if r["pci_id_corroborated"] is not True or r["last_reset_bit_exact"] is not True:raise ValueError("evidence")
    if r["proton"] not in ("ge_10_32","experimental","proton_10") or r["strategy"] not in ("direct","runtime"):raise ValueError("launch")
    cost,mean,maximum=(r[k] for k in ("model_ms","mean_rgb_delta","max_rgb_delta"))
    if any(type(x) not in (float,int) or not math.isfinite(x) or x<=0 for x in (cost,mean,maximum)) or mean>maximum:raise ValueError("metrics")
    if r["within_2ms"] is not (cost<=2) or type(r["changed_pixels"]) is not int or not 0<r["changed_pixels"]<=1280*800:raise ValueError("metrics")
    return dict(r)
class NativeAlphaProbe(HardwareBenchmark):
    CHILD="native_alpha_probe_child.py"
    TIMEOUT=750
    def ready(self):
        p=self.root/"hardware-review.zip"
        try:return p.is_file() and not p.is_symlink() and p.stat().st_size==ARCHIVE_SIZE
        except OSError:return False
    async def read_result(self):
        p=self.process;report=None
        while True:
            line=await p.stdout.readline()
            if not line:break
            if len(line)>16384:raise ValueError("oversized")
            s=line.decode("utf-8").strip()
            if s=="alpha_probe_progress=preflight":self.progress="Isolierter FSR-Kontrolltest"
            elif s=="alpha_probe_progress=probe":self.progress="Einzelner V11-Modellframe"
            elif s.startswith("alpha_probe_json="):
                if report is not None:raise ValueError("duplicate report")
                report=canonical(json.loads(s.partition("=")[2]))
        if await p.wait()!=0 or report is None:raise ValueError("child failure")
        self.report=report
        self.progress="Messung beendet" if report["status"]=="passed" else report["failure_code"]
    async def run(self):
        await super().run()
        if self.report and self.report["status"]=="failed":self.state="failed"
