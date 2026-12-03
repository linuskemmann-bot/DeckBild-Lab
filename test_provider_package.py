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
            for provider in (None,result("bundle_missing"),result("trial_failed",version="auto",diagnostic={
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
                passed=provider is not None and provider["status"]=="passed"
                self.assertEqual(row["status"],"passed" if passed else "partial")
                self.assertEqual(row["reason"],"ok" if passed else "provider_trial_incomplete")
                self.assertEqual(row["data"]["timing"],r["timing"])
                self.assertEqual(row["data"].get("provider_trial"),provider)
                self.assertEqual(c.provider_status_text(),status_text(provider))
                if provider and provider["reason"]=="trial_failed":
                    self.assertIn("Original: Versionsabfrage",c.provider_status_text())
