import asyncio,tempfile,unittest,struct,time,json
from pathlib import Path
from unittest.mock import patch,AsyncMock
from material_inventory import index,scan,canonical,empty,MAX_PER
def fixture(path,names,version=5,high=False):
    stride=304 if version==5 else 320
    toc=stride*len(names);start=32+toc
    if high:start=max(start,2**32+4096)
    size=start+len(names)*16
    header=bytearray(32);header[:8]=b"POTATO70"
    struct.pack_into("<QIH",header,8,size,toc,version)
    if version==5:struct.pack_into("<I",header,22,32+toc)
    with path.open("wb") as f:
        f.write(header)
        for i,name in enumerate(names):
            row=bytearray(stride);row[:len(name)]=name
            if version==5:struct.pack_into("<QII",row,272,start+i*16,16,16)
            else:struct.pack_into("<III",row,276,16,16,start+i*16)
            f.write(row)
        f.truncate(size)
class MaterialTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup);self.root=Path(d.name);self.p=self.root/"blob.bundle"
    def test_v5_material_and_texture_hints(self):
        fixture(self.p,[b"materials/skin.w2mg",b"materials/metallic.w2mi",b"textures/stone_n.xbm",b"meshes/stone.w2mesh",b"lighting/lightmap.xbm"])
        row,n=index(self.p,MAX_PER,time.monotonic()+10)
        self.assertEqual(row["status"],"complete");self.assertEqual(row["entries_read"],5);self.assertEqual(n,5*304)
        self.assertEqual(row["types"],{"material_graph":1,"material_instance":1,"texture":2,"mesh":1})
        self.assertEqual(row["hints"]["texture_suffix_n"],1)
        self.assertEqual(row["hints"]["metal_specular"],1)
        self.assertNotIn("stone",str(row))
    def test_legacy_and_budget(self):
        fixture(self.p,[b"test.w2mi",b"test.xbm"],3)
        row,n=index(self.p,320,time.monotonic()+10)
        self.assertEqual((row["format"],row["status"],row["entries_total"],row["entries_read"],n),(3,"partial",2,1,320))
    def test_64_bit_payload_offset_without_payload_read(self):
        fixture(self.p,[b"materials/test.w2mg"],high=True)
        row,n=index(self.p,MAX_PER,time.monotonic()+10)
        self.assertEqual(row["status"],"complete");self.assertEqual(n,304)
    def test_invalid_offset_and_unsupported_version(self):
        fixture(self.p,[b"test.w2mi"])
        with self.p.open("r+b") as f:f.seek(32+272);f.write(struct.pack("<Q",1))
        self.assertEqual(index(self.p,MAX_PER,time.monotonic()+10)[0]["status"],"invalid")
        with self.p.open("r+b") as f:f.seek(20);f.write(struct.pack("<H",9))
        self.assertEqual(index(self.p,MAX_PER,time.monotonic()+10)[0]["status"],"unsupported")
    def test_expired_budget_and_symlink(self):
        fixture(self.p,[b"test.w2mi"])
        row,n=index(self.p,MAX_PER,0)
        self.assertEqual((row["status"],row["entries_read"],n),("partial",0,0))
        q=self.root/"alias";q.symlink_to(self.p)
        self.assertEqual(index(q,MAX_PER,time.monotonic()+10)[0]["status"],"invalid")
    def test_complete_scan_and_privacy(self):
        folder=self.root/"bin/x64_dx12";folder.mkdir(parents=True)
        bundles=self.root/"content/content0/bundles";bundles.mkdir(parents=True)
        fixture(bundles/"blob.bundle",[b"private/test.w2mi",b"light/depth.xbm"])
        (bundles.parent/"texture.cache").write_bytes(b"not read")
        cfg=self.root/"bin/config/base";cfg.mkdir(parents=True);(cfg/"rendering.ini").write_text("RayTracing=true\nMotionBlur=false\n")
        with patch("material_inventory.inspect_witcher",return_value={"state":"found","targets":[{"mode":"DX12","folder":str(folder)}]}):
            r=scan(self.root)
        self.assertEqual(r["archives"][0]["archive"],"base:blob")
        self.assertEqual(r["caches"],["base:textures"])
        self.assertEqual(r["declarations"][0]["hints"],["postprocess","raytracing"])
        self.assertNotIn("private",str(r));self.assertNotIn(str(self.root),str(r))
        self.assertEqual(canonical(r),r)
        r["archives"][0]["hints"]["unknown"]=1
        with self.assertRaises(ValueError):canonical(r)
    def test_report_and_empty(self):
        from fixed_report import environment
        data={"lab_version":"0.4.36","bridge_protocol":1,"requested_profile":{"app_id":292030,"api":"unknown","scale":"stock","fg":"unknown"},"hardware":{},"material_inventory":empty("timeout")}
        self.assertEqual(environment(data),data)
        old={k:v for k,v in data.items() if k!="material_inventory"};old["lab_version"]="0.4.35"
        self.assertEqual(environment(old),old)
        with self.assertRaises(ValueError):canonical({**empty(),"index_bytes_read":1})
class MaterialController(unittest.IsolatedAsyncioTestCase):
    async def test_stock_run_transfers_material_receipt_without_game_changes(self):
        import fixed_measurement as fm
        from test_fixed_measurement import Plugin
        from fixed_report import encode
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);c=fm.FixedMeasurement(Plugin(),root/"settings",root/"runtime","deck")
            c.idle=AsyncMock(return_value=False)
            received=asyncio.Event();active=asyncio.Event()
            async def collector():
                c.store.focus(292030);c.store.ingest({"kind":"sample","app":292030,"ms":[20,21]})
                active.set();await asyncio.sleep(100)
            async def bridge(run,op,**kw):
                if op=="attach":return {"phase":"armed","passive":True,"selection":{"app_id":292030,"api":"unknown","scale":"stock","fg":"unknown"}}
                if op=="probe":return {"running":True,"seen_running":True}
                if op=="snapshot":raise ValueError("observer_not_loaded")
                if op=="release":return {"phase":"released"}
                raise AssertionError(op)
            c.bridge.request=bridge
            data={"status":"observed","archives":[],"caches":["base:textures"],"declarations":[],"index_bytes_read":0}
            async def material():
                await active.wait();received.set();return data
            with patch.object(c,"collector",collector),patch.object(c,"native_route",AsyncMock()),patch.object(c,"material_inventory_receipt",material):
                await c.begin(None)
                await asyncio.wait_for(received.wait(),5)
                await asyncio.wait_for(c.cancel(),10)
            r=c.report["stages"]["environment"]["data"]
            self.assertEqual(r["material_inventory"],data)
            self.assertEqual(len(c.box.pending()),1)
            raw=c.box.pending()[0].read_bytes()
            self.assertEqual(raw,encode(json.loads(raw)))
            self.assertEqual(json.loads(raw)["stages"]["environment"]["data"]["material_inventory"],data)
if __name__=="__main__":unittest.main()
