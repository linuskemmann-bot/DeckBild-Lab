import asyncio,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch,AsyncMock
import fixed_measurement as fm
from fixed_report import encode
from test_fixed_measurement import Plugin
from native_render_evidence import empty
from test_native_dispatch_receipt import row
from test_semantic_evidence import batch
from analyze_measurement import analyze
class NativeIntegration(unittest.IsolatedAsyncioTestCase):
    async def run_case(self,mode):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);c=fm.FixedMeasurement(Plugin(),root/"settings",root/"runtime","deck")
            c.idle=AsyncMock(return_value=False)
            ready=asyncio.Event();negotiated=asyncio.Event();ops=[]
            async def collector():
                c.store.focus(292030);c.store.ingest({"kind":"sample","app":292030,"ms":[20,21,19]})
                ready.set();await asyncio.sleep(100)
            async def bridge(run,op,**kw):
                ops.append(op)
                if op=="attach":
                    v={"phase":"armed","passive":True,"selection":{"app_id":292030,"api":"unknown","scale":"stock","fg":"unknown"}}
                    if mode not in ("legacy","late"):v["native_evidence_protocol"]=1
                    return v
                if op=="probe":
                    if mode=="late":
                        negotiated.set()
                        return {"running":True,"seen_running":True,"native_evidence_protocol":1}
                    return {"running":True,"seen_running":True}
                if op=="snapshot":raise ValueError("observer_not_loaded")
                if op=="native_snapshot":
                    actual="f"*32 if mode=="foreign" else run
                    data=empty(actual);data["ffx"]=[{**row(),"run_id":actual}];data["semantic"]=[{"offset_ms":10,"batch":batch()}]
                    if mode in ("cost","bad_cost"):
                        from test_semantic_evidence import histogram
                        from test_native_render_evidence import NativeRenderEnvelope
                        data["semantic"][0]["batch"]["rows"][6]["size"]=[1280,800]
                        cost=NativeRenderEnvelope().cost()
                        if mode=="bad_cost":cost["timestamp_frequency"]=0
                        data["histograms"]=[{"offset_ms":20,"semantic_index":0,"sample":histogram(),"cost":cost}]
                    if mode=="interval":
                        from test_semantic_session_receipt import sample
                        data=empty(run);data["intervals"]=[{"offset_ms":5000,"sample":sample()}]
                    return {"evidence":data}
                if op=="release":return {"phase":"released"}
                raise AssertionError(op)
            c.bridge.request=bridge
            with patch.object(c,"collector",collector),patch.object(c,"native_route",AsyncMock()),patch.object(c,"material_inventory_receipt",AsyncMock(return_value={"status":"unavailable","archives":[],"caches":[],"declarations":[],"index_bytes_read":0})):
                await c.begin(None)
                await asyncio.wait_for(ready.wait(),5)
                if mode=="late":await asyncio.wait_for(negotiated.wait(),5)
                await asyncio.wait_for(c.cancel(),10)
            self.assertEqual(len(c.box.pending()),1)
            raw=c.box.pending()[0].read_bytes();report=json.loads(raw)
            self.assertEqual(raw,encode(report))
            self.assertEqual(report["stages"]["gameplay"]["data"]["segments"][0]["sample_count"],3)
            return report,ops
    async def test_native_snapshot_reaches_private_outbox(self):
        report,ops=await self.run_case("native")
        d=report["stages"]["gameplay"]["data"]
        self.assertIn("native_snapshot",ops)
        self.assertEqual(d["native_evidence_status"],"reported")
        self.assertEqual(d["render_inputs"]["depth"]["status"],"dispatch_metadata")
        self.assertEqual(d["render_inputs"]["motion"]["status"],"dispatch_metadata")
        self.assertEqual(d["native_render_evidence"]["run_id"],report["run_id"])
        a=analyze(report)
        self.assertEqual(a["inputs"]["normals"]["status"],"tag_metadata")
        self.assertFalse(a["gpu_execution_verified"])
    async def test_late_negotiation_reaches_same_outbox(self):
        report,ops=await self.run_case("late")
        self.assertIn("native_snapshot",ops)
        self.assertEqual(report["stages"]["gameplay"]["data"]["native_evidence_status"],"reported")
    async def test_compact_cost_reaches_canonical_private_outbox(self):
        report,ops=await self.run_case("cost")
        data=report["stages"]["gameplay"]["data"]
        self.assertEqual(data["native_evidence_status"],"reported")
        a=analyze(report)
        cost=a["native_evidence_summary"]["compact_pass_cost"]
        self.assertAlmostEqual(cost["dispatch_barrier_ms_total"],.8)
        self.assertEqual(cost["max_single_pass_buffer_allocation_estimate_bytes"],196608)
        self.assertFalse(cost["full_frame_overhead_measured"])
        self.assertFalse(a["gpu_execution_verified"])
    async def test_invalid_cost_keeps_ordinary_frame_data(self):
        report,ops=await self.run_case("bad_cost")
        data=report["stages"]["gameplay"]["data"]
        self.assertEqual(data["native_evidence_status"],"invalid_receipt")
        self.assertNotIn("native_render_evidence",data)
        self.assertEqual(data["segments"][0]["sample_count"],3)
    async def test_interval_only_reaches_same_outbox(self):
        report,ops=await self.run_case("interval")
        d=report["stages"]["gameplay"]["data"]
        self.assertEqual(d["native_evidence_status"],"reported")
        self.assertEqual(d["render_inputs"]["depth"]["status"],"unavailable")
        a=analyze(report)
        self.assertEqual(a["inputs"]["albedo"]["status"],"tag_metadata")
        self.assertEqual(a["native_evidence_summary"]["semantic"]["intervals"],1)
        self.assertFalse(a["gpu_execution_verified"])
    async def test_legacy_and_foreign_host_keep_frames(self):
        for mode,expected in (("legacy","not_advertised"),("foreign","invalid_receipt")):
            report,ops=await self.run_case(mode);d=report["stages"]["gameplay"]["data"]
            self.assertEqual(d["native_evidence_status"],expected)
            self.assertNotIn("native_render_evidence",d)
            self.assertEqual(d["render_inputs"]["depth"]["status"],"unavailable")
            if mode=="legacy":self.assertNotIn("native_snapshot",ops)
if __name__=="__main__":unittest.main()
