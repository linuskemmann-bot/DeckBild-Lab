"""Test the extracted release controller, not an unshipped research copy."""
import asyncio,tempfile,unittest
from pathlib import Path
from unittest.mock import patch,AsyncMock
from fixed_provider_trial import result,status_text
from fsr_report import canonical
from test_fixed_measurement import Plugin,fsr

class PackageProviderTests(unittest.IsolatedAsyncioTestCase):
    async def test_partial_provider_keeps_gpu_measurements_and_visible_reason(self):
        import fixed_measurement as fm
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            c=fm.FixedMeasurement(Plugin(),root/"settings",root/"runtime","deck")
            c.report={"stages":{"fsr":{},"gameplay":{}}}
            for provider in (None,result("managed_profile_not_applicable"),result("bundle_missing"),result("trial_failed",version="auto",diagnostic={
                    "mode":"direct","stage":"query","outer_exit":25,"child_exit":1}),result("ok",1,"3.1.2")):
                r=fsr()
                if provider is not None:r["provider_trial"]=provider
                class Bench:
                    def __init__(self,*args):self.report=r;self.state="complete";self.progress=""
                    def start(self,*args):
                        self.task=asyncio.create_task(asyncio.sleep(0))
                        return "started"
                    async def stop(self):pass
                with patch.object(c,"idle",AsyncMock(return_value=True)),patch.object(c,"persist"):
                    await c.measure_benchmark("fsr",Bench,canonical)
                row=c.report["stages"]["fsr"]
                self.assertEqual(row["status"],"passed")
                self.assertEqual(row["reason"],"ok")
                self.assertEqual(row["data"]["timing"],r["timing"])
                self.assertEqual(row["data"].get("provider_trial"),provider)
                self.assertEqual(c.provider_status_text(),status_text(provider))
                if provider and provider["reason"]=="trial_failed":
                    self.assertIn("Original: Versionsabfrage",c.provider_status_text())

    async def test_namespace_research_never_downgrades_successful_fsr(self):
        import fixed_measurement as fm
        from namespace_trial_receipt import result as ns_result,status_text as ns_text
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);c=fm.FixedMeasurement(Plugin(),root/"settings",root/"runtime","deck")
            c.report={"stages":{"fsr":{},"gameplay":{}}}
            for ns in (ns_result("trial_failed",stage="launch"),ns_result("prerequisites"),ns_result("ok","3.1.5",1)):
                r=fsr();r.update(provider_trial=result("ok",1,"3.1.5"),namespace_trial=ns)
                class Bench:
                    def __init__(self,*args):self.report=r;self.state="complete";self.progress=""
                    def start(self,*args):self.task=asyncio.create_task(asyncio.sleep(0));return "started"
                    async def stop(self):pass
                with patch.object(c,"idle",AsyncMock(return_value=True)),patch.object(c,"persist"):
                    await c.measure_benchmark("fsr",Bench,canonical)
                row=c.report["stages"]["fsr"]
                self.assertEqual((row["status"],row["reason"]),("passed","ok"))
                self.assertEqual(row["data"]["namespace_trial"],ns)
                self.assertIn(ns_text(ns),c.provider_status_text())

    async def test_managed_profile_skips_stock_worker_without_claiming_parity(self):
        import fixed_measurement as fm
        from hardware_benchmark import FSRBenchmark
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);c=fm.FixedMeasurement(Plugin(),root/"settings",root/"runtime","deck")
            for scale,fg,expected in (("fsr3","off",True),("stock","unknown",False),("fsr3","on",False)):
                c.report={"stages":{"fsr":{},"environment":{"data":{"requested_profile":{"scale":scale,"fg":fg}}}}}
                r=fsr();r["provider_trial"]=result("managed_profile_not_applicable")
                class Bench(FSRBenchmark):
                    def __init__(self,*args):super().__init__(*args);self.report=r;self.state="complete"
                    def start(self,*args):
                        self.task=asyncio.create_task(asyncio.sleep(0))
                        self.flag=self.child_env(SimpleNamespace(pw_dir="/synthetic")).get("DECKBILD_SKIP_STOCK_PROVIDER")
                        self_test.assertEqual(self.flag,"1" if expected else None)
                        return "started"
                    async def stop(self):pass
                self_test=self
                with patch.object(c,"idle",AsyncMock(return_value=True)),patch.object(c,"persist"):
                    await c.measure_benchmark("fsr",Bench,canonical)
                self.assertEqual(c.report["stages"]["fsr"]["status"],"passed")
                self.assertFalse(c.report["stages"]["fsr"]["data"]["provider_trial"]["game_qualified"])
        for code in ("observation_invalid_receipt","bridge_failed","session_missing","invalid_phase","response_limit"):
            self.assertEqual(fm.observer_reason(ValueError(code)),code)
        self.assertEqual(fm.observer_reason(ValueError("/private/path")),"observation_missing")
