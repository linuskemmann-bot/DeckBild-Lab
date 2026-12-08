"""Experimental, explicit standalone Vulkan benchmark supervisor.
Only the pinned CI-bundled payload is eligible; no download or game injection.
Child runs as the Decky user, not root. Completed reports are queued by the explicit opt-in integration.
"""
import asyncio, json, os, pwd, re, signal, stat
from pathlib import Path

class HardwareBenchmark:
    CHILD='hardware_benchmark_child.py'
    TIMEOUT=900
    CAPTURE_WORKER_SIGNALS=False
    def worker_phase(self,phase):pass
    def worker_error(self,exc):pass
    async def drain_worker_stderr(self,stream):pass
    def __init__(self,root,user,on_complete=None):
        self.root=Path(root);self.user=user;self.on_complete=on_complete;self.task=None;self.process=None
        self.state="idle";self.progress="";self.report=None
    def child_env(self,pw):
        return {"HOME":pw.pw_dir,"PATH":"/usr/bin:/bin","LANG":"C.UTF-8"}
    def ready(self):
        return any(all((self.root/n).is_file() and not (self.root/n).is_symlink() for n in names) for names in (("hardware-compare.py","chain-bench","SHA256SUMS","COMMIT.txt"),("factorial-bench","SHA256SUMS","COMMIT.txt","previous388.f32","w32_f2.f32","w32_f4.f32")))
    def status(self):
        return {"state":self.state,"ready":self.ready(),"progress":self.progress,"report_available":self.report is not None}
    def start(self,confirmed,active):
        if confirmed is not True or active:return "close_games"
        if self.task and not self.task.done():return "already_running"
        if not self.ready():return "package_missing"
        self.report=None;self.state="running";self.progress="";self.task=asyncio.create_task(self.run())
        return "started"
    async def stop(self):
        if self.task and not self.task.done():
            self.task.cancel()
            try:await self.task
            except asyncio.CancelledError:pass
        if self.state=="running":self.state="cancelled"
        return self.status()
    async def terminate(self):
        p=self.process;self.process=None
        if p is None:return
        # The child starts a private session and its benchmark children inherit it.
        # Kill the group even if the Python supervisor exited first.
        try:os.killpg(p.pid,signal.SIGTERM)
        except ProcessLookupError:return
        try:await asyncio.wait_for(p.wait(),3)
        except asyncio.TimeoutError:pass
        # The leader can exit while descendants remain in its private group.
        try:os.killpg(p.pid,signal.SIGKILL)
        except ProcessLookupError:pass
        await p.wait()
    async def run(self):
        stderr_task=None
        try:
            if self.CAPTURE_WORKER_SIGNALS:self.worker_phase('user_guard')
            if not self.user or self.user=="root":raise ValueError("wrong user")
            pw=pwd.getpwnam(self.user)
            if pw.pw_uid==0 or os.geteuid() not in (0,pw.pw_uid):raise ValueError("wrong user")
            groups=os.getgrouplist(pw.pw_name,pw.pw_gid)
            if pw.pw_gid==0 or 0 in groups:raise ValueError("unexpected root group")
            kwargs=dict(user=pw.pw_uid,group=pw.pw_gid,extra_groups=groups) if os.geteuid()==0 else {}
            if self.CAPTURE_WORKER_SIGNALS:self.worker_phase('spawn')
            spawning=asyncio.create_task(asyncio.create_subprocess_exec(
                "/usr/bin/python3","-I","-u",str(Path(__file__).resolve().with_name(self.CHILD)),
                str(self.root),env=self.child_env(pw),
                stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.PIPE if self.CAPTURE_WORKER_SIGNALS else asyncio.subprocess.DEVNULL,
                limit=131072,start_new_session=True,**kwargs))
            try:self.process=await asyncio.shield(spawning)
            except asyncio.CancelledError:
                # A cancel during spawn must not orphan the newly created child.
                self.process=await spawning
                raise
            if self.CAPTURE_WORKER_SIGNALS:
                self.worker_phase('startup')
                stderr_task=asyncio.create_task(self.drain_worker_stderr(self.process.stderr))
            await asyncio.wait_for(self.read_result(),self.TIMEOUT)
            self.state="complete" if self.report is not None else "failed"
        except asyncio.CancelledError:
            self.state="cancelled";raise
        except Exception as exc:
            if self.CAPTURE_WORKER_SIGNALS:self.worker_error(exc)
            self.state="failed";self.progress="Messung fehlgeschlagen oder Zeitlimit erreicht."
        finally:
            try:await self.terminate()
            finally:
                if stderr_task is not None:
                    try:await asyncio.wait_for(stderr_task,2)
                    except (asyncio.TimeoutError,OSError,ValueError):pass
    async def read_result(self):
        p=self.process;report=None
        while True:
            line=await p.stdout.readline()
            if not line:break
            if len(line)>120000:raise ValueError("oversized result")
            s=line.decode("utf-8").strip()
            if re.fullmatch(r"factor=[24] mode=[a-z0-9_]+ pass=[0-9]+",s):self.progress=s
            elif s.startswith("report_json="):
                if report is not None:raise ValueError("duplicate report")
                candidate=json.loads(s[len("report_json="):])
                if candidate.get("complete") is not True or candidate.get("software_test") is not False:raise ValueError("not physical result")
                report=candidate
        if await p.wait()!=0 or report is None:raise ValueError("benchmark failed")
        if self.on_complete:self.on_complete(report)
        self.report=report
    def export(self):
        return json.dumps(self.report,indent=2,allow_nan=False) if self.report is not None else ""

class FSRBenchmark(HardwareBenchmark):
    CHILD='fsr_benchmark_child.py'
    TIMEOUT=3000
    managed_profile=False
    def child_env(self,pw):
        e=super().child_env(pw)
        if self.managed_profile is True:e['DECKBILD_SKIP_STOCK_PROVIDER']='1'
        return e
    def start(self,confirmed,active):
        from fsr_report import identity
        result=super().start(confirmed,active)
        if result=='started':
            self.ident=identity();self.checkpoint=None;self.checkpoint_stage="none"
            self.supervisor_phase="interrupted";self.child_exit=None
        return result
    def finish_report(self,report):
        self.report=report
        if self.on_complete:
            try:self.on_complete(report)
            except Exception:self.progress='Bericht lokal verfügbar; Speichern für Upload fehlgeschlagen.'
    def ready(self):
        return all((self.root/n).is_file() and not (self.root/n).is_symlink() for n in ('manifest.json','direct-fsr.exe','standalone-fsr-test.py'))
    async def read_result(self):
        from fsr_report import receipt
        p=self.process;report=None
        self.checkpoint=None;self.checkpoint_stage="none";self.supervisor_phase="stream_error";self.child_exit=None
        while True:
            line=await p.stdout.readline()
            if not line:break
            if len(line)>120000:raise ValueError('oversized result')
            s=line.decode('utf-8').strip()
            if s.startswith('fsr_progress='):
                m=re.fullmatch(r'fsr_progress=timing:(1280x800|1120x1080|1600x900):(bypass|same-on)',s)
                if m:self.progress='GPU-Zeitmessung '+m[1]+(' – FSR' if m[2]=='bypass' else ' – FSR + Modell')
                elif s=='fsr_progress=Isolierte Witcher-Provider-Prüfung':self.progress='Isolierte Witcher-Provider-Prüfung'
                elif s=='fsr_progress=Privater Proton-FSR-Test':self.progress='Privater Proton-FSR-Test'
                else:self.progress='Vorprüfung: Proton / DirectX 12 / FSR' if 'separat' in s else 'Vollständiger FSR-Test läuft.'
            elif s.startswith(('fsr_checkpoint_compat_json=','fsr_checkpoint_timing_json=','fsr_checkpoint_provider_json=')):
                self.supervisor_phase="invalid_receipt"
                label,raw=s.split('=',1)
                stage={"fsr_checkpoint_compat_json":"compat","fsr_checkpoint_timing_json":"timing","fsr_checkpoint_provider_json":"provider"}[label]
                if report is not None or (self.checkpoint_stage,stage) not in (("none","compat"),("compat","timing"),("timing","provider")):
                    raise ValueError('checkpoint order')
                value=receipt(json.loads(raw),self.ident)
                if value["status"]!="passed" or "namespace_trial" in value or ("provider_trial" in value)!=(stage=="provider") or ("timing" in value)!=(stage!="compat") or (stage=="provider" and value["provider_trial"]["status"]!="passed"):
                    raise ValueError('invalid checkpoint')
                if self.checkpoint is not None:
                    if {k:v for k,v in value.items() if k!=("provider_trial" if stage=="provider" else "timing")}!=self.checkpoint:
                        raise ValueError('checkpoint changed')
                self.checkpoint=value;self.checkpoint_stage=stage;self.supervisor_phase="stream_error"
            elif s.startswith('fsr_report_json='):
                self.supervisor_phase="invalid_receipt"
                if report is not None:raise ValueError('duplicate report')
                r=json.loads(s[len('fsr_report_json='):])
                if r.get('runtime_approved') is not False or r.get('status') not in ('passed','failed'):raise ValueError('invalid report')
                report=receipt(r,self.ident)
                self.supervisor_phase="stream_error"
        self.child_exit=await p.wait()
        if self.child_exit!=0:
            self.supervisor_phase="child_exit";raise ValueError('FSR child failed')
        if report is None:
            self.supervisor_phase="no_report";raise ValueError('FSR result missing')
        if self.checkpoint is not None:
            comparable={k:v for k,v in report.items() if k not in (("namespace_trial",) if self.checkpoint_stage=="provider" else ("provider_trial","namespace_trial"))}
            if self.checkpoint_stage=="provider" and "namespace_trial" not in report:
                self.supervisor_phase="invalid_receipt";raise ValueError("namespace receipt missing")
            if comparable!=self.checkpoint:
                self.supervisor_phase="invalid_receipt";raise ValueError('final changed checkpoint')
        self.finish_report(report)
        if report['status']!='passed':
            self.progress='FSR-Kompatibilität nicht bestätigt: '+self.report['failure_code']+'. Diagnose wird privat übertragen.'
        elif not self.progress.startswith('Bericht lokal'):
            timing=self.report.get('timing')
            if timing:
                n=len(timing['cases'])
                self.progress=f'24 Kompatibilitätsframes bestanden; GPU-Zeitmessung {n}/3 Auflösungen. Kein Spieltest.'
            else:self.progress='24 Testframes erfolgreich. Kein Spieltest.'
    async def run(self):
        await super().run()
        if self.state=='failed' and self.report is None:
            from fsr_report import receipt
            from provider_trial_receipt import result
            checkpoint=getattr(self,"checkpoint",None)
            diagnostic={"phase":getattr(self,"supervisor_phase","interrupted"),
                        "checkpoint":getattr(self,"checkpoint_stage","none"),
                        "child_exit":getattr(self,"child_exit",None)}
            if checkpoint is None:
                self.finish_report(receipt({"status":"failed","failure_code":"supervisor_failed",
                                            "supervisor_diagnostic":diagnostic},self.ident))
            else:
                value=dict(checkpoint,supervisor_diagnostic=diagnostic)
                if self.checkpoint_stage=="provider":
                    from namespace_trial_receipt import result as ns_result
                    value["namespace_trial"]=ns_result("worker_failed",stage="supervisor_interrupted",child_exit=diagnostic["child_exit"])
                else:
                    value["provider_trial"]=result("trial_failed",version="auto",diagnostic={"mode":"setup","stage":"supervisor_interrupted","outer_exit":None,"child_exit":diagnostic["child_exit"]})
                self.finish_report(receipt(value,self.ident))
                self.state="complete"
        if self.report is not None and self.report.get('status')=='failed':self.state='failed'
