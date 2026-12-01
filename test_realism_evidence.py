import os,tempfile,time,unittest
from pathlib import Path
from realism_evidence import NativeLog,valid_evidence,RealismEvidence
from unittest.mock import patch
from telemetry import Store
PREFIX="[20:00:00.123456] [I] DeckBild Realism native: "
TIMING="native_gpu_timing samples=15 mean_ms=1.2000 min_ms=0.9000 max_ms=1.5000 correction_only=1"
class TestRealismEvidence(unittest.TestCase):
    def test_only_new_completed_and_stopped(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"OptiScaler.log";p.write_text(PREFIX+TIMING+"\n")
            log=NativeLog();self.assertEqual(log.poll(p,now=0)["state"],"waiting")
            def append(s):
                with p.open("a") as f:f.write(PREFIX+s+"\n")
            append("native_preview=submitted model=confirmed_auto color_only=1")
            self.assertEqual(log.poll(p,now=1)["state"],"submitted")
            append(TIMING);self.assertEqual(log.poll(p,now=2)["mean_ms"],1.2)
            self.assertEqual(log.poll(p,now=18)["state"],"stale")
            append("native_preview=stopped reason=gpu_budget");self.assertEqual(log.poll(p,now=19),{"state":"stopped","route":"native","reason":"gpu_budget","historical":"completed"})
            append(TIMING);self.assertEqual(log.poll(p,now=20)["state"],"stopped")
            p.rename(Path(d)/"old");p.write_text(PREFIX+TIMING+"\n")
            self.assertEqual(log.poll(p,now=21)["state"],"waiting")
    def test_historical_and_blocked(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"DeckBildRealism.log";p.write_text(PREFIX+"native_preview=stopped reason=gpu_budget\n")
            log=NativeLog();self.assertEqual(log.poll(p,now=0),{"state":"waiting","historical":"stopped"})
            with p.open("a") as f:f.write(PREFIX+"native_status reason=color_not_observed\n")
            self.assertEqual(log.poll(p,now=1),{"state":"blocked","route":"native","reason":"color_not_observed","historical":"stopped"})
            self.assertEqual(log.poll(p,now=17)["state"],"stale")
            self.assertEqual(valid_evidence({"state":"blocked","reason":"private/path","historical":"private/path"}),{"state":"blocked"})
            self.assertEqual(valid_evidence({"state":[]}),{"state":"unknown"})
    def test_upstream_function_prefix(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"DeckBildRealism.log"
            p.write_text("[20:00:00.123456] [I] DllMain DeckBild Realism native probe: DXGI-only stage=2\n")
            log=NativeLog();self.assertEqual(log.poll(p,now=0),{"state":"waiting","historical":"startup"})
            with p.open("a") as f:f.write("[20:00:01.123456] [I] WrappedIDXGISwapChain4::Present::<lambda_1>::operator () DeckBild Realism native: "+TIMING+"\n")
            self.assertEqual(log.poll(p,now=1)["state"],"gpu_confirmed")
            self.assertEqual(log.poll(p,now=17)["state"],"stale")
            with p.open("a") as f:f.write("20:00:02.123456\tI\toperator() DeckBild Realism native: "+TIMING+"\n")
            self.assertEqual(log.poll(p,now=18)["state"],"gpu_confirmed")
    def test_managed_route_and_session_boundary(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"DeckBildRealism.log";p.write_text("")
            log=NativeLog();self.assertEqual(log.poll(p,now=0)["state"],"waiting")
            managed=PREFIX.replace("native:","managed:")
            def append(line):
                with p.open("a") as f:f.write(managed+line+"\n")
            append(TIMING);self.assertEqual(log.poll(p,now=1)["state"],"waiting")
            append("managed_preview=submitted model=direct_hdr PQ=1")
            self.assertEqual(log.poll(p,now=2)["state"],"submitted")
            append(TIMING.replace("native_","managed_"))
            self.assertEqual(log.poll(p,now=3)["route"],"managed")
            self.assertEqual(log.poll(p,now=4)["state"],"gpu_confirmed")
            append("managed_preview=stopped reason=low_memory")
            self.assertEqual(log.poll(p,now=5)["reason"],"low_memory")
            append("managed_startup=1")
            self.assertEqual(log.poll(p,now=6)["state"],"waiting")
            append(TIMING.replace("native_","managed_"))
            self.assertEqual(log.poll(p,now=7)["state"],"gpu_confirmed")
    def test_native_crlf_startup_clears_previous_stop(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"DeckBildRealism.log";p.write_bytes(b"")
            log=NativeLog();log.poll(p,now=0)
            with p.open("ab") as f:f.write((PREFIX+"native_preview=stopped reason=low_memory\r\n").encode())
            self.assertEqual(log.poll(p,now=1)["state"],"stopped")
            with p.open("ab") as f:f.write(b"[20:00:00.123456] [I] DeckBild Realism native probe: DXGI-only stage=2\r\n")
            self.assertEqual(log.poll(p,now=2)["state"],"waiting")
            with p.open("ab") as f:f.write((PREFIX+TIMING+"\r\n").encode())
            self.assertEqual(log.poll(p,now=3)["state"],"gpu_confirmed")
    def test_sanitized_and_no_stale_success(self):
        self.assertEqual(valid_evidence({"state":"gpu_confirmed","samples":1,"min_ms":2,"mean_ms":1,"max_ms":3})["state"],"unknown")
        with tempfile.TemporaryDirectory() as d:
            s=Store(Path(d));s.focus(292030)
            s.ingest({"kind":"graphics","app":292030,"realism":{"state":"gpu_confirmed","samples":15,"min_ms":.9,"mean_ms":1.2,"max_ms":1.5,"log":"private"}})
            r=s.report()["graphics"]["realism_evidence"];self.assertEqual(r["latest"]["state"],"gpu_confirmed");self.assertNotIn("log",r["latest"])
            s.focus(0);self.assertEqual(s.realism_status()["state"],"unknown")
    def test_dedicated_log_only(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d);(folder/"OptiScaler.log").write_text(PREFIX+TIMING+"\n")
            with patch("realism_evidence.inspect_witcher",return_value={"targets":[{"mode":"DX12","folder":d}]}):
                e=RealismEvidence(folder);self.assertEqual(e.poll(292030)["state"],"unknown")
                self.assertEqual(e.path,folder/"DeckBildRealism.log")
                (folder/"DeckBildRealism.log").write_text("")
                self.assertEqual(e.poll(292030)["state"],"waiting")
                with e.path.open("a") as f:f.write(PREFIX+TIMING+"\n")
                self.assertEqual(e.poll(292030)["state"],"gpu_confirmed")
                self.assertEqual(e.poll(0)["state"],"unknown")
    def test_absence_symlink_and_invalid(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"log";log=NativeLog()
            self.assertEqual(log.poll(p)["state"],"unknown")
            p.symlink_to("/etc/passwd");self.assertEqual(log.poll(p)["state"],"unknown")
