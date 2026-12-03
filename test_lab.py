import base64,json,tempfile,unittest,urllib.error
from pathlib import Path
from telemetry import Store
from private_sync import GitHubSync,error_code,pending_reports
from device_auth import DeviceLogin,refresh_config,TARGET_REPO,TARGET_REPO_ID,CODE_URL,TOKEN_URL,VERIFY_URL
from hardware import Hardware,safe_metrics
from graphics import image_stats,GraphicsReader,WlArray
from render_bridge import valid_packet,read_packet
import ctypes,time
from unittest.mock import patch
import sys,types,importlib,asyncio
class FakeSync(GitHubSync):
    def __init__(self,path,private=True):
        super().__init__(path);self.private=private;self.calls=[];self.files={}
    def request(self,cfg,method,suffix='',data=None):
        self.calls.append((method,suffix))
        if not suffix:return {'private':self.private,'visibility':'private' if self.private else 'public','full_name':cfg['repo'],'default_branch':'main'}
        name=suffix.split('?')[0]
        if method=='GET':
            if name in self.files:return {'type':'file','content':self.files[name]}
            raise urllib.error.HTTPError('https://api.github.com',404,'missing',None,None)
        self.files[name]=data['content'];return {'ok':True}
class Tests(unittest.TestCase):
    def test_adapter_connection_freshness(self):
        with tempfile.TemporaryDirectory() as t:
            s=Store(t)
            self.assertEqual(s.graphics_status()['adapter_state'],'idle')
            with patch('telemetry.time.monotonic',return_value=100):
                s.focus(292030)
                self.assertEqual(s.graphics_status()['adapter_state'],'waiting')
                data={'kind':'graphics','app':292030,'bridge':{'frame_id':1,'source':'local_adapter_unverified'}}
                s.ingest(data)
                self.assertEqual(s.graphics_status()['adapter_state'],'live')
            with patch('telemetry.time.monotonic',return_value=121):
                s.ingest(data)
                self.assertEqual(s.graphics_status()['adapter_state'],'stale')
                self.assertEqual(s.graphics_status()['adapter_age_s'],21)
                s.ingest(dict(data,bridge=dict(data['bridge'],frame_id=2)))
                self.assertEqual(s.graphics_status()['adapter_state'],'live')
                s.focus(43)
                self.assertEqual(s.graphics_status()['adapter_state'],'waiting')
    def test_collection_and_persistence(self):
        with tempfile.TemporaryDirectory() as t:
            s=Store(t);s.focus(769);self.assertIsNone(s.active);s.focus(292030)
            s.ingest({'kind':'sample','app':292030,'ms':[10,20,60,float('nan'),-1,True]})
            s.ingest({'kind':'sample','app':1,'ms':[100]});r=s.report()
            self.assertEqual(r['sample_count'],3);self.assertEqual(r['fps_from_mean'],33.33);self.assertEqual(r['over_50ms'],1)
            s.focus(100);records=json.loads(s.export())['reports'];self.assertEqual(records[0]['status'],'focus_changed')
            self.assertEqual(records[0]['app_id'],292030);self.assertEqual(s.active['app_id'],100)
    def test_invalid_and_empty(self):
        with tempfile.TemporaryDirectory() as t:
            s=Store(t);s.focus(True);self.assertIsNone(s.active);s.focus(4)
            s.ingest({'kind':'sample','app':4,'ms':[1]*4097});self.assertEqual(s.report()['sample_count'],0)
            s.finish('stopped');self.assertEqual(json.loads(s.export())['reports'][0]['sample_count'],0)
    def test_retention(self):
        with tempfile.TemporaryDirectory() as t:
            s=Store(t)
            for i in range(1,111):s.focus(i);s.finish('stopped')
            self.assertEqual(len(list(Path(t).glob('*.json'))),100);self.assertEqual(len(json.loads(s.export())['reports']),20)
    def test_private_upload_idempotent(self):
        with tempfile.TemporaryDirectory() as t:
            c=FakeSync(Path(t)/'cfg.json');c.configure('owner/repo','token-123456789012345')
            self.assertEqual(c.path.stat().st_mode&0o777,0o600)
            r={'session_id':'a'*32,'status':'stopped','sample_count':10,'app_id':1,'secret':'never-upload'}
            self.assertTrue(c.upload(r));self.assertTrue(c.upload(r));self.assertEqual(sum(m=='PUT' for m,_ in c.calls),1)
            self.assertNotIn('secret',json.loads(base64.b64decode(next(iter(c.files.values())))))
            c.private=False
            with self.assertRaises(ValueError):c.upload(dict(r,session_id='b'*32))
            self.assertEqual(len(c.files),1)
            c.disable();self.assertIsNone(c.config())
    def test_public_and_invalid_rejected(self):
        with tempfile.TemporaryDirectory() as t:
            c=FakeSync(Path(t)/'cfg.json',False)
            with self.assertRaises(ValueError):c.configure('owner/repo','token-123456789012345')
            self.assertFalse(c.path.exists())
            with self.assertRaises(ValueError):c.configure('owner/../x','token-123456789012345')
    def test_recording_not_uploaded(self):
        with tempfile.TemporaryDirectory() as t:
            c=FakeSync(Path(t)/'cfg.json');c.configure('owner/repo','token-123456789012345')
            self.assertFalse(c.upload({'session_id':'a'*32,'status':'recording','sample_count':1}))
            self.assertFalse(c.upload({'session_id':'a'*32,'status':'stopped','sample_count':0}))
            self.assertEqual(len(c.files),0)
    def test_hardware_mock_files_and_missing_sensors(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            def put(name,value):
                p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(value)
            put('proc/stat','cpu 100 0 30 100 10 0 0 0\n')
            put('proc/meminfo','MemTotal: 16000000 kB\nMemAvailable: 8000000 kB\nSwapTotal: 0 kB\nSwapFree: 0 kB\n')
            put('sys/class/drm/card1/device/vendor','0x1002')
            put('sys/class/drm/card1/device/gpu_busy_percent','75')
            put('sys/class/drm/card1/device/pp_dpm_sclk','0: 200Mhz\n1: 1100Mhz *')
            h=Hardware(root);first=h.sample();self.assertEqual(first['gpu_busy_pct'],75);self.assertEqual(first['gpu_clock_mhz'],1100);self.assertNotIn('gpu_temp_c',first);self.assertNotIn('cpu_busy_pct',first)
            put('proc/stat','cpu 120 0 40 170 10 0 0 0\n')
            self.assertEqual(h.sample()['cpu_busy_pct'],30)
            self.assertEqual(safe_metrics({'gpu_busy_pct':float('nan'),'cpu_busy_pct':101,'foo':2,'ram_used_mib':2}),{'ram_used_mib':2})
    def test_hardware_windows_and_segment_rollover(self):
        with tempfile.TemporaryDirectory() as t:
            with patch('telemetry.time.monotonic',return_value=1000):
                s=Store(t);s.focus(292030);s.ingest({'kind':'hardware','app':292030,'metrics':{'gpu_busy_pct':50,'foo':9}});s.ingest({'kind':'sample','app':292030,'ms':[20,60]});self.assertTrue(s.mark('stutter'));old=s.active['session_id']
            with patch('telemetry.time.monotonic',return_value=1035):
                s.ingest({'kind':'hardware','app':292030,'metrics':{'gpu_busy_pct':100}})
                r=s.report();self.assertEqual(r['hardware']['gpu_busy_pct']['mean'],75);self.assertEqual(len(r['windows']),2);self.assertEqual(r['markers'][0]['kind'],'stutter')
                from fixed_report import performance,performance_windows
                self.assertEqual(performance(r)['windows'][0]['p95_ms_upper_bin'],61)
                self.assertEqual(r['windows'][0]['over33'],1)
                old_window={k:v for k,v in r['windows'][0].items() if k not in ('p95_ms_upper_bin','over33')}
                self.assertEqual(performance_windows([old_window])[0],old_window)
                invalid=dict(r['windows'][0],over33=0)
                with self.assertRaises(ValueError):performance_windows([invalid])
            with patch('telemetry.time.monotonic',return_value=1601):
                s.ingest({'kind':'heartbeat','app':292030})
                self.assertNotEqual(s.active['session_id'],old);self.assertEqual(s.active['app_id'],292030);self.assertEqual(json.loads((Path(t)/(old+'.json')).read_text())['status'],'interval_complete')
    def test_hardware_only_private_upload(self):
        with tempfile.TemporaryDirectory() as t:
            c=FakeSync(Path(t)/'cfg.json');c.configure('owner/repo','token-123456789012345')
            self.assertTrue(c.upload({'session_id':'c'*32,'status':'interval_complete','sample_count':0,'hardware':{'gpu_busy_pct':{'mean':55}},'windows':[]}))
    def test_graphics_image_statistics(self):
        black=image_stats(bytes(64*64*3),1280,800)
        self.assertEqual(black['dark_fraction'],1);self.assertEqual(black['mean_luma_code'],0);self.assertEqual(sum(black['luma_histogram']),4096)
        white=image_stats(bytes([255])*(64*64*3),1280,800)
        self.assertEqual(white['bright_fraction'],1);self.assertEqual(white['mean_edge_proxy'],0)
        red=image_stats(bytes([255,0,0])*(64*64),1280,800)
        self.assertAlmostEqual(red['mean_luma_code'],.2126);self.assertEqual(red['rgb_mean'],[1,0,0])
        with self.assertRaises(ValueError):image_stats(b'',1280,800)
    def test_display_capabilities_not_active_hdr(self):
        r=GraphicsReader.__new__(GraphicsReader);r.display_info={}
        vals=(ctypes.c_uint32*4)(40,60,90,999)
        a=WlArray(16,16,ctypes.cast(vals,ctypes.c_void_p))
        r._on_active_display_info(None,None,None,None,None,7,ctypes.byref(a))
        self.assertEqual(r.display_info,{'internal_display':True,'hdr_supported':True,'vrr_supported':True,'supported_refresh_hz':[40,60,90]})
        self.assertNotIn('hdr_active',r.display_info)
    def test_render_bridge_schema(self):
        p={'schema':1,'app_id':42,'unix':100,'frame_id':3,'api':'vulkan','render_width':1280,'gpu_render_ms':12.5,'metallic_mean':float('nan'),'buffers':{'depth':True,'fake':True},'secret':'not allowed'}
        r=valid_packet(p,42,100);self.assertEqual(r['source'],'local_adapter_unverified')
        self.assertEqual(r['buffers'],{'depth':True});self.assertNotIn('secret',r);self.assertNotIn('metallic_mean',r)
        self.assertIsNone(valid_packet(p,41,100));self.assertIsNone(valid_packet(p,42,120));self.assertIsNone(valid_packet(dict(p,frame_id=-1),42,100))
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/'packet.json';path.write_text(json.dumps(dict(p,unix=time.time())))
            self.assertIsNotNone(read_packet(path,42))
            symlink=Path(t)/'link';symlink.symlink_to(path);self.assertIsNone(read_packet(symlink,42))
    def test_pressure_gate_and_malformed_bridge(self):
        from worker import capture_allowed
        self.assertFalse(capture_allowed({}))
        self.assertFalse(capture_allowed({'ram_total_mib':15000,'ram_used_mib':14000}))
        self.assertFalse(capture_allowed({'ram_total_mib':15000,'ram_used_mib':10000,'memory_pressure_avg10':10}))
        self.assertTrue(capture_allowed({'ram_total_mib':15000,'ram_used_mib':10000,'memory_pressure_avg10':0}))
        with tempfile.TemporaryDirectory() as d:
            s=Store(d);s.focus(292030)
            s.ingest({'kind':'graphics','app':292030,'bridge':{'unexpected':'invalid'},'realism':{'state':'stopped','reason':'low_memory'}})
            s.ingest({'kind':'graphics','app':292030,'bridge':{'frame_id':-1}})
            self.assertEqual(s.graphics_status()['bridge_samples'],0)
            self.assertEqual(s.report()['graphics']['realism_evidence']['reason_counts'],{'low_memory':1})
            s.ingest({'kind':'graphics_error','app':292030,'code':'capture_memory_pressure'})
            self.assertEqual(s.graphics_status()['error'],'capture_memory_pressure')
    def test_graphics_report_storage_and_reset(self):
        with tempfile.TemporaryDirectory() as t:
            s=Store(t);s.focus(42)
            s.ingest({'kind':'graphics','app':42,'display':{'hdr_supported':True},'bridge':{'frame_id':2,'source':'local_adapter_unverified'}})
            s.ingest({'kind':'graphics','app':42,'display':{},'bridge':{'frame_id':2,'source':'local_adapter_unverified'}})
            s.ingest({'kind':'image_stats','app':42,'stats':image_stats(bytes(64*64*3),1280,800)})
            self.assertEqual(s.graphics_status()['bridge_samples'],1);self.assertEqual(s.graphics_status()['image_samples'],1)
            self.assertTrue(s.report()['graphics']['display']['hdr_supported'])
            s.focus(43);self.assertEqual(s.graphics_status()['image_samples'],0);self.assertEqual(s.graphics_status()['display'],{})
    def test_graphics_only_private_sync(self):
        with tempfile.TemporaryDirectory() as t:
            c=FakeSync(Path(t)/'cfg.json');c.configure('owner/repo','token-123456789012345')
            self.assertTrue(c.upload({'session_id':'d'*32,'status':'interval_complete','sample_count':0,'graphics':{'display':{'hdr_supported':True}}}))
    def test_adapter_resource_catalog(self):
        row={'width':1280,'height':800,'format_id':41,'usage_bits':16,'created':2}
        packet={'schema':1,'app_id':42,'unix':100,'frame_id':4,'producer':'reshade_metadata','output_hdr_encoding':True,'depth_candidate_bound':True,'depth_candidate_width':1280,'resource_catalog':[dict(row,secret='drop'),dict(row,created=-1)]}
        accepted=valid_packet(packet,42,100)
        self.assertEqual(accepted['resource_catalog'],[row])
        self.assertTrue(accepted['output_hdr_encoding']);self.assertNotIn('hdr_active',accepted);self.assertNotIn('buffers',accepted)
        with tempfile.TemporaryDirectory() as t:
            s=Store(t);s.focus(42)
            s.ingest({'kind':'graphics','app':42,'bridge':accepted})
            s.ingest({'kind':'graphics','app':42,'bridge':dict(accepted,frame_id=5)})
            g=s.report()['graphics'];self.assertEqual(g['resource_catalog'],[row]);self.assertEqual(len(g['adapter_samples']),2)
            self.assertNotIn('resource_catalog',g['adapter_samples'][0]['data'])
            s.focus(43);self.assertEqual(s.graphics_status()['catalog_count'],0)
    def test_queue_oldest_first_and_filters(self):
        def row(sid,**kw):return dict({'session_id':sid*32,'status':'stopped','sample_count':1},**kw)
        data=[row('a'),row('b',status='recording'),row('c'),row('d',sample_count=0),row('e',sample_count=0,hardware={'x':1}),row('c'),{'session_id':None},None]
        self.assertEqual([x['session_id'] for x in pending_reports(data,{'a'*32})],['e'*32,'c'*32])
    def test_sync_errors_are_safe_codes(self):
        for status,expected in [(401,'sync_auth'),(403,'sync_permission_or_limit'),(404,'sync_repo_access'),(409,'sync_conflict'),(422,'sync_rejected'),(429,'sync_rate_limit')]:
            self.assertEqual(error_code(urllib.error.HTTPError('https://api.github.com/secret',status,'token secret',None,None)),expected)
        self.assertEqual(error_code(ValueError('private repository required')),'sync_not_private')
        self.assertEqual(error_code(ValueError('token secret')),'sync_failed')
        self.assertEqual(error_code(TimeoutError('secret')),'sync_network')
    def test_invalid_config_types(self):
        with tempfile.TemporaryDirectory() as t:
            c=FakeSync(Path(t)/'cfg.json')
            for invalid in [[],{'repo':42},None]:
                c.path.write_text(json.dumps(invalid));c.path.chmod(0o600)
                self.assertIsNone(c.config())

class SyncFlowTests(unittest.IsolatedAsyncioTestCase):
    async def test_real_decky_api_startup_and_shutdown(self):
        # Decky's documented API v1 exports only the plugin-scoped directory names.
        # Do not provide aliases for nonexistent DECKY_SETTINGS_DIR / DECKY_RUNTIME_DIR.
        with tempfile.TemporaryDirectory() as t:
            runtime=Path(t)/'runtime';settings=Path(t)/'settings'
            runtime.mkdir();settings.mkdir()
            api=types.ModuleType('decky')
            api.DECKY_PLUGIN_RUNTIME_DIR=str(runtime)
            api.DECKY_PLUGIN_SETTINGS_DIR=str(settings)
            with patch.dict(sys.modules,{'decky':api}):
                backend=importlib.import_module('main')
                with patch.object(backend,'decky',api):
                    p=backend.Plugin()
                    await p._main()
                    try:
                        status=await p.status()
                        self.assertFalse(status['recording'])
                        self.assertEqual(status['upload'],'local_only')
                        self.assertEqual(p.store.path,runtime/'reports')
                        self.assertEqual(p.sync.path,settings/'private-upload.json')
                        self.assertEqual(p.pref,settings/'recording-enabled.json')
                        self.assertEqual(p.capture_pref,settings/'image-analysis.json')
                        self.assertEqual(status['bridge_path'],str(runtime/'render-bridge.json'))
                        self.assertTrue((runtime/'reports').is_dir())
                        self.assertTrue((await p.set_image_analysis(True))['image_analysis'])
                        self.assertTrue(p.capture_pref.is_file())
                        self.assertFalse((await p.sync_now())['sync_verified'])
                        self.assertFalse(p.sync.path.exists())
                    finally:
                        await p._unload()
                    self.assertTrue(p.sync_task.done())
                    self.assertTrue(p.device_task.done())

    async def test_one_button_measurement_does_not_require_graphics_mod(self):
        from unittest.mock import AsyncMock
        from fixed_measurement import FixedMeasurement,Bridge
        from test_fixed_measurement import Plugin
        with patch.dict(sys.modules,{'decky':types.ModuleType('decky')}):
            backend=importlib.import_module('main')
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);p=backend.Plugin()
            settings=root/"DeckBild Lab";settings.mkdir()
            p.fixed=FixedMeasurement(Plugin(),settings,root/"runtime","deck")
            p.fixed.bridge=Bridge(settings)
            p.optiscaler_adapter=AsyncMock(side_effect=AssertionError("must not install a graphics mod"))
            p.set_image_analysis=AsyncMock(side_effect=AssertionError("must not enable image capture"))
            self.assertEqual(await p.start_measurement(),{"error":"confirmation_required"})
            ready=asyncio.Event()
            async def simulated_run():
                ready.set()
                await asyncio.sleep(100)
            with patch.object(p.fixed,"run",simulated_run):
                result=await p.start_measurement(None,True)
                self.assertTrue(result["standalone"])
                await asyncio.wait_for(ready.wait(),5)
                await p.cancel_measurement()
            self.assertEqual(p.fixed.phase,"finished")
            self.assertEqual(len(p.fixed.box.pending()),1)
            p.optiscaler_adapter.assert_not_awaited()
            p.set_image_analysis.assert_not_awaited()

    async def test_benchmark_and_recording_interlock(self):
        from unittest.mock import AsyncMock,Mock
        with patch.dict(sys.modules,{'decky':types.ModuleType('decky')}):
            backend=importlib.import_module('main')
        p=backend.Plugin();p.lock=asyncio.Lock();p.enabled=True;p.store=Mock(active=None)
        p.realism_benchmark=Mock()
        p._helper=AsyncMock(return_value='idle')
        self.assertEqual(await p.start_realism_benchmark(True),'close_games')
        p._helper.assert_not_awaited()
        p.enabled=False;p._helper.return_value='busy_or_unknown'
        self.assertEqual(await p.start_realism_benchmark(True),'close_games')
        p.realism_benchmark.start.assert_not_called()
        p._helper.return_value='idle';p.realism_benchmark.start.return_value='started'
        self.assertEqual(await p.start_realism_benchmark(True),'started')
        p.realism_benchmark.status.return_value={'state':'running'}
        p.status=AsyncMock(return_value={'recording':False})
        self.assertFalse((await p.set_recording(True))['recording'])
        from fixed_measurement import FixedMeasurement
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);settings=root/"DeckBild Lab";settings.mkdir()
            p.fsr_benchmark=Mock()
            p.fsr_benchmark.status.return_value={"state":"idle"}
            p.fixed=FixedMeasurement(p,settings,root/"runtime","deck")
            self.assertEqual(await p.start_measurement(None,True),{"error":"measurement_busy"})
            self.assertIsNone(p.fixed.report)
    async def test_manual_check_and_upload(self):
        with tempfile.TemporaryDirectory() as t:
            with patch.dict(sys.modules,{'decky':types.ModuleType('decky')}):
                backend=importlib.import_module('main')
            p=backend.Plugin()
            p.sync=FakeSync(Path(t)/'cfg.json');p.sync_lock=asyncio.Lock()
            p.store=Store(Path(t)/'reports');p.closing=False
            p.synced=set();p.sync_pending=None;p.sync_count=0;p.sync_error=None;p.sync_verified=False;p.sync_last_ok=None
            await p._sync_once(check=True)
            self.assertEqual(p.sync.calls,[])
            self.assertTrue((await p.configure_upload('owner/repo','token-123456789012345'))['ok'])
            await p._sync_once(check=True)
            self.assertTrue(p.sync_verified);self.assertEqual(p.sync_pending,0)
            self.assertFalse(any(m=='PUT' for m,_ in p.sync.calls))
            p.store.focus(42);p.store.ingest({'kind':'sample','app':42,'ms':[20,30]});p.store.finish('stopped')
            p.sync.private=False
            await p._sync_once(check=True)
            self.assertEqual(p.sync_error,'sync_not_private');self.assertFalse(p.sync_verified);self.assertEqual(p.sync_pending,1)
            p.sync.private=True
            await p._sync_once(check=True)
            self.assertTrue(p.sync_verified);self.assertEqual(p.sync_count,1);self.assertEqual(p.sync_pending,0)
            await p._sync_once(check=True)
            self.assertEqual(sum(m=='PUT' for m,_ in p.sync.calls),1)
            await p.disable_upload()
            self.assertFalse(p.sync_verified);self.assertIsNone(p.sync_last_ok);self.assertEqual(p.sync_count,0)

    async def test_background_sync_and_persisted_receipts(self):
        with tempfile.TemporaryDirectory() as t:
            with patch.dict(sys.modules,{'decky':types.ModuleType('decky')}):
                backend=importlib.import_module('main')
            p=backend.Plugin()
            p.sync=FakeSync(Path(t)/'cfg.json');p.sync_lock=asyncio.Lock()
            p.store=Store(Path(t)/'reports');p.closing=False
            p.synced=set();p.sync_pending=None;p.sync_count=0;p.sync_error=None;p.sync_verified=False;p.sync_last_ok=None
            self.assertTrue((await p.configure_upload('owner/repo','token-123456789012345'))['ok'])
            p.store.focus(42);p.store.ingest({'kind':'sample','app':42,'ms':[20,30]});p.store.finish('stopped')
            p.SYNC_INTERVAL=0.01
            task=asyncio.create_task(p._sync_loop())
            try:
                # No status RPC or frontend invocation while the worker runs.
                async def wait_for_upload():
                    while p.sync_count!=1:await asyncio.sleep(0.01)
                await asyncio.wait_for(wait_for_upload(),2)
            finally:
                p.closing=True;await asyncio.wait_for(task,2)
            self.assertEqual(p.sync_pending,0)
            self.assertEqual(p.sync_total,1)
            self.assertEqual(p.sync_other,0)
            self.assertEqual(sum(m=='PUT' for m,_ in p.sync.calls),1)
            restarted=backend.Plugin()
            restarted.sync=FakeSync(Path(t)/'cfg.json');restarted.sync_lock=asyncio.Lock()
            restarted.store=Store(Path(t)/'reports');restarted.closing=False
            restarted.synced=set();restarted.sync_pending=None;restarted.sync_count=0;restarted.sync_error=None;restarted.sync_verified=False;restarted.sync_last_ok=None
            await restarted._sync_once()
            self.assertEqual(restarted.sync_count,1)
            self.assertEqual(restarted.sync_pending,0)
            self.assertFalse(any(m=='PUT' for m,_ in restarted.sync.calls))
            records=json.loads(restarted.store.export())['reports']
            self.assertEqual(restarted.sync.confirmed_ids(records),{records[0]['session_id']})
            changed=[dict(records[0],sample_count=99)]
            self.assertEqual(restarted.sync.confirmed_ids(changed),set())
            restarted.sync.configure('owner/other','token-123456789012345')
            self.assertEqual(restarted.sync.confirmed_ids(records),set())

class DeviceAuthTests(unittest.TestCase):
    def setUp(self):
        self.now=100
        self.responses=[]
        self.calls=[]
        self.client="Iv23liExample12345"
        self.device=DeviceLogin(self.client,self.transport,lambda:self.now,lambda:1000)
    def transport(self,url,fields):
        self.calls.append((url,dict(fields)))
        return self.responses.pop(0)
    def code(self,**kw):
        return dict({"user_code":"ABCD-1234","device_code":"x"*40,"verification_uri":VERIFY_URL,"expires_in":900,"interval":5},**kw)
    def token(self):
        return {"access_token":"ghu_"+"x"*36,"expires_in":28800,"refresh_token":"ghr_"+"y"*36,"refresh_token_expires_in":15897600}
    def test_device_poll_and_secret_isolation(self):
        self.responses=[self.code(),{"error":"authorization_pending"},{"error":"slow_down","interval":10},self.token()]
        status=self.device.start()
        self.assertEqual(status["user_code"],"ABCD-1234")
        self.assertNotIn("x"*40,json.dumps(status))
        self.assertIsNone(self.device.poll());self.assertEqual(len(self.calls),1)
        self.now=105;self.assertIsNone(self.device.poll())
        self.now=110;self.assertIsNone(self.device.poll())
        self.now=119;self.assertIsNone(self.device.poll())
        self.now=120;cfg=self.device.poll()
        self.assertEqual(cfg["repo"],TARGET_REPO)
        self.assertEqual(cfg["client_id"],self.client)
        self.assertEqual(cfg["expires_at"],29800)
        self.assertIsNone(self.device.secret)
        self.assertNotIn(cfg["token"],json.dumps(self.device.status()))
        self.assertNotIn(cfg["refresh_token"],json.dumps(self.device.status()))
        self.assertEqual(self.calls[-1][1]["grant_type"],"urn:ietf:params:oauth:grant-type:device_code")
        self.assertEqual(self.calls[-1][1]["repository_id"],str(TARGET_REPO_ID))
    def test_wrong_url_and_missing_registration_fail_closed(self):
        self.responses=[self.code(verification_uri="https://example.com")]
        self.assertEqual(self.device.start()["state"],"invalid_response")
        self.assertIsNone(self.device.secret)
        unset=DeviceLogin("",self.transport)
        self.assertEqual(unset.start()["state"],"app_not_configured")
    def test_cancel_deny_expire(self):
        self.responses=[self.code(),{"error":"access_denied"},self.code(expires_in=10),self.code()]
        self.device.start();self.now=105;self.device.poll()
        self.assertEqual(self.device.state,"denied")
        self.device.start();self.now=115;self.device.poll()
        self.assertEqual(self.device.state,"expired")
        self.device.start();self.device.cancel()
        self.assertIsNone(self.device.secret)
        self.assertIsNone(self.device.poll())
    def test_refresh_rotates_credentials_and_preserves_scope(self):
        cfg={"repo":TARGET_REPO,"token":"ghu_"+"z"*36,"auth":"device","client_id":self.client,"expires_at":100,"refresh_token":"ghr_"+"a"*36,"refresh_expires_at":5000}
        self.responses=[self.token()]
        with patch("device_auth.CLIENT_ID",self.client):
            refreshed=refresh_config(cfg,self.transport,now=100)
            self.assertEqual(refreshed["token"],self.token()["access_token"])
            self.assertEqual(refreshed["refresh_token"],self.token()["refresh_token"])
            self.assertEqual(self.calls[-1][1]["grant_type"],"refresh_token")
            self.assertEqual(self.calls[-1][0],TOKEN_URL)
            self.assertEqual(refresh_config(refreshed,self.transport,now=101),refreshed)
            with self.assertRaises(ValueError):refresh_config(dict(cfg,repo="owner/other"),self.transport,now=100)
            with self.assertRaises(ValueError):refresh_config(dict(cfg,refresh_expires_at=99),self.transport,now=100)
    def test_non_app_token_rejected(self):
        self.responses=[self.code(),{"access_token":"gho_"+"x"*36}]
        self.device.start();self.now=105
        self.assertIsNone(self.device.poll());self.assertEqual(self.device.state,"auth_failed")

if __name__=='__main__':unittest.main()

class TLSContextTests(unittest.TestCase):
    def test_system_ca_bundle_preserves_verification(self):
        import ssl,private_sync
        with patch.object(private_sync.ssl,'create_default_context') as create, patch.object(private_sync.os.path,'isfile',return_value=True), patch.object(private_sync.urllib.request,'build_opener') as build:
            context=create.return_value
            private_sync.github_opener()
            context.load_verify_locations.assert_called_once_with(cafile='/etc/ssl/certs/ca-certificates.crt')
            self.assertIs(build.call_args.args[1]._context,context)
    def test_real_context_requires_certificate_and_hostname(self):
        import ssl,private_sync,urllib.request
        opener=private_sync.github_opener()
        context=next(h._context for h in opener.handlers if isinstance(h,urllib.request.HTTPSHandler))
        self.assertEqual(context.verify_mode,ssl.CERT_REQUIRED)
        self.assertTrue(context.check_hostname)
