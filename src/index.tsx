import { ButtonItem, PanelSection, PanelSectionRow, ToggleField, TextField, staticClasses } from "@decky/ui";
import { callable, definePlugin, toaster } from "@decky/api";
import { useState, useEffect } from "react";
import { FaFlask } from "react-icons/fa";

// Fixed offline QR for https://github.com/login/device, 29 modules plus quiet zone.
const deviceQrRows=[533611135,273882177,391827037,390932573,390464605,273649473,534074751,1811968,11358057,307341119,255520967,218967432,444255738,3924001,533887092,175281032,143796971,317847064,430037825,431375800,100240225,488557824,156435071,387044673,166920285,400046941,387848797,155079745,200428927];
function DeviceQR(){return <svg role="img" aria-label="GitHub Geräteanmeldung QR-Code" viewBox="0 0 37 37" width="148" height="148" shapeRendering="crispEdges"><rect width="37" height="37" fill="white"/><path fill="black" d={deviceQrRows.map((row,y)=>Array.from({length:29},(_,x)=>(row>>>x)&1?`M${x+4} ${y+4}h1v1h-1z`:"").join("")).join("")}/></svg>;}

type Session = { app_id: number; duration_s: number; sample_count: number; fps_from_mean: number | null; recent_fps: number | null; p95_ms_upper_bin: number | null; over_50ms: number };
type DeviceLogin = {available:boolean;state:string;user_code:string|null;verification_uri:string;expires_in:number};
type Status = {fsr_benchmark?:{state:string;ready:boolean;progress:string;report_available:boolean;upload_state:string;pending:number;uploaded:number};realism_evidence?:{state:string;samples?:number;mean_ms?:number;min_ms?:number;max_ms?:number;reason?:string;historical?:string;route?:string};realism_benchmark?:{state:string;ready:boolean;progress:string;report_available:boolean;upload_state:string;pending:number;uploaded:number};adapter_package?:string;device_login:DeviceLogin; recording: boolean; session: Session | null; error: string | null; saved: number; effect: string; upload: string; sync_count:number; sync_error:string|null; sync_pending:number|null; sync_total?:number|null; sync_other?:number|null; sync_worker_active?:boolean; sync_last_attempt?:number|null; sync_last_ok:number|null; sync_verified:boolean; hardware:Record<string,number>; image_analysis:boolean; graphics:{adapter_state?:string;adapter_age_s?:number|null;display:{hdr_supported?:boolean;vrr_supported?:boolean;supported_refresh_hz?:number[]};image_samples:number;bridge_samples:number;catalog_count:number;latest_adapter:{api?:string;render_width?:number;render_height?:number;upscale_width?:number;upscale_height?:number;buffers?:Record<string,boolean>;output_width?:number;output_height?:number;color_encoding?:string;depth_candidate_bound?:boolean;depth_candidate_width?:number;depth_candidate_height?:number;producer?:string}|null;error:string|null} };
const status = callable<[],Status>("status");
const startFsrBenchmark=callable<[confirmed:boolean],string>("start_fsr_benchmark");
const stopFsrBenchmark=callable<[],unknown>("stop_fsr_benchmark");
const exportFsrBenchmark=callable<[],string>("export_fsr_benchmark");
const startRealismBenchmark=callable<[confirmed:boolean],string>("start_realism_benchmark");
const stopRealismBenchmark=callable<[],unknown>("stop_realism_benchmark");
const exportRealismBenchmark=callable<[],string>("export_realism_benchmark");
const setRecording = callable<[enabled:boolean],Status>("set_recording");
const startMeasurement = callable<[],Status & {adapter_setup:string}>("start_measurement");
const exportReports = callable<[],string>("export_reports");
const configureUpload=callable<[repo:string,token:string],{ok:boolean;error?:string}>("configure_upload");
const startDevice=callable<[],DeviceLogin>("start_device_login");
const cancelDevice=callable<[],DeviceLogin>("cancel_device_login");
const syncNow=callable<[],Status>("sync_now");
const disableUpload=callable<[],boolean>("disable_upload");
const setImageAnalysis=callable<[enabled:boolean],Status>("set_image_analysis");
const planLaunch=callable<[current:string,action:string],{state:string;options:string|null}>("plan_adapter_launch");
type AdapterScan={app_id:number;state:string;targets:{mode:string;state:string;proxies:string[];addon_present:boolean;addon_managed?:boolean;bridge_configured?:boolean}[]};
const inspectGame=callable<[],AdapterScan>("inspect_adapter_game");
const manageGame=callable<[mode:string,action:string,confirmed:boolean],string>("manage_adapter_game");
const optiAdapter=callable<[action:string,confirmed:boolean],string>("optiscaler_adapter");
const installLabel=(v:string)=>({installed:"Add-on installiert. Startoption noch erforderlich.",installed_auto:"Fertig. Starte The Witcher 3. Lab prüft die Verbindung automatisch.",removed_auto:"Lab-Adapter entfernt. Deine übrige Grafik bleibt unverändert.",removed:"Lab-Add-on entfernt.",existing_file:"Datei oder Einrichtungsnachweis bereits vorhanden.",not_managed:"Keine von Lab verwaltete Installation.",changed_file:"Datei verändert – Entfernung verweigert.",custom_path:"Abweichender ReShade-Add-on-Pfad – keine Änderung.",package_unavailable:"Adapterpaket fehlt oder ungültig.",game_running:"Spiel vollständig beenden.",target_unavailable:"Spielordner nicht eindeutig.",reshade_required:"Vorhandenes ReShade erforderlich.",wrong_user:"Steam-Benutzer oder Dateirechte nicht eindeutig.",filesystem_conflict:"Dateikonflikt – Einrichtung gestoppt.",confirmation_required:"Bestätigung erforderlich."}[v]??"Unbekannter Status");
const scanLabel=(state:string)=>({not_found:"Nicht gefunden",home_unavailable:"Steam-Benutzer nicht erkannt",ambiguous:"Mehrere Installationen",exe_not_found:"Spiel-EXE fehlt",found:"Gefunden",reshade_candidate:"ReShade-Hinweise",proxy_present:"Grafik-DLL vorhanden",reshade_config_only:"Nur ReShade-Konfiguration",no_reshade_evidence:"Kein ReShade-Hinweis"}[state]??"Unbekannt");
type Page = "home" | "performance" | "graphics" | "adapter" | "sync" | "connect";
const note={fontSize:12,lineHeight:"1.45",opacity:.78,overflowWrap:"anywhere" as const,minWidth:0};
function Metric({label,value}:{label:string;value:string|number}) {
  return <div style={{display:"flex",alignItems:"baseline",justifyContent:"space-between",gap:8,width:"100%",minWidth:0,fontSize:13,lineHeight:"1.45"}}><span style={{opacity:.75,minWidth:0,overflowWrap:"anywhere"}}>{label}</span><span style={{textAlign:"right",minWidth:0,overflowWrap:"anywhere",fontWeight:600}}>{value}</span></div>;
}
const fmt=(v:number|null|undefined,unit="",digits=0)=>typeof v==="number"&&Number.isFinite(v)?v.toFixed(digits)+unit:"–";
const yes=(v:boolean|undefined)=>v===undefined?"–":v?"Ja":"Nein";
const errorText=(e:string|null|undefined)=>({gamescope_unavailable:"Gamescope-Messung nicht verfügbar",gamescope_disconnected:"Gamescope getrennt",worker_timeout:"Messdienst antwortet nicht",worker_restart:"Messdienst startet neu",collector_error:"Messdienstfehler",invalid_worker_data:"Ungültige Messdaten",sync_failed:"Upload fehlgeschlagen",sync_auth:"Token abgelaufen oder ungültig",sync_permission_or_limit:"GitHub verweigert Zugriff oder begrenzt Anfragen",sync_repo_access:"Repository nicht erreichbar oder Token ohne Zugriff",sync_not_private:"Repository muss privat sein",sync_conflict:"Berichtskonflikt – keine Daten überschrieben",sync_rejected:"GitHub lehnt den Bericht ab",sync_rate_limit:"GitHub-Anfragelimit erreicht",sync_http:"GitHub-Anfrage fehlgeschlagen",sync_network:"Netzwerkverbindung fehlgeschlagen",sync_report_size:"Bericht überschreitet Größenlimit",sync_config:"Repository oder Token ungültig",decoder_unavailable:"Bilddecoder fehlt",capture_unavailable:"Bildaufnahme nicht verfügbar",capture_timeout:"Bildaufnahme abgelaufen",capture_memory_pressure:"Bildanalyse bei Speicherdruck ausgesetzt",focus_changed:"Spielfokus gewechselt",capture_runtime_unavailable:"Temporärer Speicher fehlt",invalid_capture:"Ungültige Aufnahme",unsupported_capture:"Bildformat nicht unterstützt",invalid_dimensions:"Ungültige Bildgröße"}[e??""]??(e?"Diagnosefehler":""));
function Content() {
  const [s,setS]=useState<Status|null>(null);
  const [page,setPage]=useState<Page>("home");
  const [error,setError]=useState("");
  const [offline,setOffline]=useState(false);
  const [busy,setBusy]=useState(false);
  const [repo,setRepo]=useState("linuskemmann-bot/DeckBild-Lab-Data");
  const [token,setToken]=useState("");
  const [launch,setLaunch]=useState("");
  const [currentLaunch,setCurrentLaunch]=useState("");
  const [launchPlanState,setLaunchPlanState]=useState("");
  const makeLaunchPlan=(kind:string)=>void action(async()=>{const r=await planLaunch(currentLaunch,kind);setLaunchPlanState(r.state);setLaunch(r.options??"");});
  const [scan,setScan]=useState<AdapterScan|null>(null);
  const [opti,setOpti]=useState("checking");
  const refreshAdapter=async()=>{setOpti("checking");setScan(await inspectGame());setOpti(await optiAdapter("check",false));};
  const changeOpti=(kind:string)=>void action(async()=>{const result=await optiAdapter(kind,true);setInstallResult(({connected:"Fertig. Starte The Witcher 3. Lab erkennt neue Daten automatisch.",disconnected:"OptiScaler-Verbindung entfernt. Grafikprofil unverändert.",already_configured:"Bereits eingerichtet.",bridge_changed:"Verbindungspfad geändert. Entferne zuerst die bisherige Verbindung.",other_adapter_present:"Ein ReShade-Adapter ist vorhanden. Entferne ihn zuerst, um zwei Datenquellen zu vermeiden."} as Record<string,string>)[result]??installLabel(result));await refreshAdapter();});
  const [removeConfirm,setRemoveConfirm]=useState(false);
  const [launchOpen,setLaunchOpen]=useState(false);
  const [launchKind,setLaunchKind]=useState("add");
  const [installResult,setInstallResult]=useState("");
  const manage=(mode:string,kind:string)=>void action(async()=>{const result=await manageGame(mode,kind,true);setInstallResult(installLabel(result));setRemoveConfirm(false);setScan(await inspectGame());if(result==="installed"){setLaunchKind("add");setLaunchOpen(true);}if(result==="removed"){setLaunchKind("remove");setLaunchOpen(true);}});
  const [report,setReport]=useState("");
  useEffect(()=>{
    let mounted=true,running=false;
    const refresh=async()=>{if(running)return;running=true;try{const next=await status();if(mounted){setS(next);setOffline(false);}}catch{if(mounted)setOffline(true);}finally{running=false;}};
    void refresh();const timer=setInterval(()=>void refresh(),2000);
    return ()=>{mounted=false;clearInterval(timer);};
  },[]);
  const navigate=(p:Page)=>{setError("");setToken("");setLaunch("");setCurrentLaunch("");setLaunchPlanState("");setReport("");setManual(false);setRemoveConfirm(false);setLaunchOpen(false);setLaunchKind("add");setInstallResult("");setPage(p);if(p==="adapter"){setScan(null);setOpti("checking");void action(refreshAdapter);}};
  const action=async(fn:()=>Promise<void>)=>{setBusy(true);setError("");try{await fn();}catch{setError("Aktion fehlgeschlagen. Bitte erneut versuchen.");}finally{setBusy(false);}};
  const [setupNote,setSetupNote]=useState("");
  const toggle=(v:boolean)=>void action(async()=>{
    if(!v){setS(await setRecording(false));setSetupNote("");return;}
    const next=await startMeasurement();
    setS(next);
    setSetupNote(next.adapter_setup==="benchmark_running"?"Bitte Hardwaretest zuerst beenden.":["connected","already_configured"].includes(next.adapter_setup)
      ?"Grafikadapter bereit. Live-Daten werden erst im Spiel bestätigt."
      :next.adapter_setup==="game_running"
      ?"Messung läuft. Neue Grafikadapter-Verbindung erst bei geschlossenem Spiel möglich."
      :"Messung ohne zusätzlichen Renderadapter. Grafikprofil unverändert.");
  });
  const toggleImage=(v:boolean)=>void action(async()=>setS(await setImageAnalysis(v)));
  const copy=async(value:string)=>{try{await navigator.clipboard.writeText(value);toaster.toast({title:"DeckBild Lab",body:"Kopiert"});return true;}catch{return false;}};
  const exportNow=()=>void action(async()=>{const v=await exportReports();if(!await copy(v))setReport(v);});
  const connect=()=>void action(async()=>{
    const result=await configureUpload(repo.trim(),token.trim());setToken("");
    if(result.ok){setS(await status());navigate("sync");toaster.toast({title:"DeckBild Lab",body:"Privates Repository verbunden"});}
    else setError(errorText(result.error)||"Verbindung fehlgeschlagen.");
  });
  const disconnect=()=>void action(async()=>{await disableUpload();setS(await status());});
  const t=s?.session,h=s?.hardware,g=s?.graphics,a=g?.latest_adapter;
  const target=scan?.targets.find(x=>x.mode==="DX12")??scan?.targets[0];
  const live=g?.adapter_state==="live"&&t?.app_id===292030;
  const running=t?.app_id===292030;
  const optiReady=opti==="ready"||opti==="already_configured"||opti==="bridge_changed"||opti==="inactive_connection";
  const canInstall=!optiReady&&target?.state==="reshade_candidate"&&!target.addon_present&&!target.addon_managed&&s?.adapter_package==="bundled";
  const connected=s?.upload==="private_github";
  const device=s?.device_login;
  const [manual,setManual]=useState(false);
  const btn=(label:string,onClick:()=>void,disabled=false)=><PanelSectionRow><ButtonItem layout="below" disabled={disabled} onClick={onClick}>{label}</ButtonItem></PanelSectionRow>;
  const metric=(label:string,value:string|number)=><PanelSectionRow><Metric label={label} value={value}/></PanelSectionRow>;
  const info=(message:string)=><PanelSectionRow><div style={note}>{message}</div></PanelSectionRow>;
  return <>
    {page!=="home"&&<PanelSection>{btn("Zur Übersicht",()=>navigate("home"),busy)}</PanelSection>}
    {(offline||error)&&<PanelSection>{info(offline?"Backend nicht erreichbar.":error)}</PanelSection>}
    {page==="home"&&<>
      <PanelSection title="Messung">
        {btn(busy?"Messung wird eingerichtet …":s?.recording?"Messung stoppen":"Messung starten",()=>toggle(!s?.recording),busy||!s||offline)}
        {metric("Status",s?.recording?(t?"Messung läuft":"Warte auf Spiel"):"Bereit")}
        {metric("Realism",({unknown:"Nicht nachgewiesen",waiting:"Warte auf neue GPU-Daten",submitted:"Gelb · GPU-Auftrag eingereicht",gpu_confirmed:"Grün · GPU-Berechnung bestätigt",stopped:"Rot · Effekt gestoppt",stale:"Gelb · keine aktuellen Daten",blocked:"Gelb · Korrektur übersprungen"} as Record<string,string>)[s?.realism_evidence?.state??"unknown"]??"Nicht nachgewiesen")}
        {s?.realism_evidence?.route&&metric("Realism-Pfad",s.realism_evidence.route==="managed"?"OptiScaler":"Spielstandard")}
        {s?.realism_evidence?.state==="gpu_confirmed"&&metric("Realism GPU-Zeit",fmt(s.realism_evidence.mean_ms," ms",3))}
        {s?.realism_evidence?.reason==="gpu_budget"&&info("GPU-Leistungsgrenze erreicht.")}
        {s?.realism_evidence?.reason==="low_memory"&&info("Realism-Speicherreserve unterschritten. Korrektur gestoppt.")}
        {s?.realism_evidence?.state==="blocked"&&info(({gpu_busy:"Vorherige GPU-Arbeit noch nicht abgeschlossen",low_memory:"Speicherreserve unterschritten",warmup:"Startschutz",color_not_observed:"Farbraum noch nicht bestätigt",color_unsupported:"Farbraum nicht unterstützt",present1_unsupported:"Present1 noch nicht unterstützt",present_flags:"Nicht unterstützte Bildausgabe",guard_stopped:"Start-/Zeitwächter gestoppt",output_stopped:"Ausgabe gestoppt",timing_unavailable:"GPU-Zeitmessung nicht verfügbar"} as Record<string,string>)[s.realism_evidence.reason??""] || "Host meldet eine übersprungene Korrektur")}
        {s?.realism_evidence?.historical&&info("Älterer Lognachweis (nicht live): "+({startup:"Host gestartet",swapchain:"Swapchain erkannt",color:"Farbraum beobachtet",submitted:"GPU-Auftrag",completed:"GPU-Timing",stopped:"Effekt gestoppt",blocked:"Korrektur übersprungen"} as Record<string,string>)[s.realism_evidence.historical])}
        {info("Host-Protokollnachweis, keine Garantie sichtbarer Bildänderung. Fehlende Logdaten sind kein Aus-Nachweis.")}
        {t&&metric("Steam-App",t.app_id)}
        {t&&metric("Messabschnitt",fmt(t.duration_s," s"))}
        {setupNote&&info(setupNote)}
        {s?.error&&info(errorText(s.error))}
      </PanelSection>
      <PanelSection title="Performance">
        {metric("Gemessene FPS",fmt(t?.recent_fps,"",1))}
        {metric("Frametime P95 (Obergrenze)",fmt(t?.p95_ms_upper_bin," ms"))}
        {metric("Native FPS","Nicht separat gemessen")}
        {metric("Generierte FPS","Nicht separat gemessen")}
        {metric("Messwerte",t?.sample_count??0)}
        {metric("Frames über 50 ms",t?.over_50ms??0)}
      </PanelSection>
      <PanelSection title="Grafikdaten">
        {metric("Renderadapter",live?"Live · Metadaten":g?.adapter_state==="stale"?"Keine neuen Daten":t?"Nicht bestätigt":"Warte auf Spiel")}
        {metric("Renderauflösung",live&&a?.render_width&&a?.render_height?`${a.render_width} × ${a.render_height}`:"–")}
        {metric("Upscaling-Ziel",live&&a?.upscale_width&&a?.upscale_height?`${a.upscale_width} × ${a.upscale_height}`:"–")}
        {metric("Ausgabe",live&&a?.output_width&&a?.output_height?`${a.output_width} × ${a.output_height}`:"–")}
        {metric("Tiefenpuffer vorhanden",live?yes(a?.buffers?.depth):"–")}
        {metric("Bewegungsvektoren vorhanden",live?yes(a?.buffers?.motion):"–")}
        {metric("Belichtungspuffer vorhanden",live?yes(a?.buffers?.exposure):"–")}
        {metric("Bildproben",g?.image_samples??0)}
        {metric("Adapterproben",g?.bridge_samples??0)}
        {g?.error&&info(errorText(g.error))}
        {info("Bildstatistik und Puffer-Metadaten, keine Bilddateien oder Pufferinhalte.")}
      </PanelSection>
      <PanelSection title="Hardware">
        {metric("GPU / CPU",fmt(h?.gpu_busy_pct," %")+" / "+fmt(h?.cpu_busy_pct," %"))}
        {metric("GPU-Temperatur",fmt(h?.gpu_temp_c," °C"))}
        {metric("CPU-Temperatur",fmt(h?.cpu_temp_c," °C"))}
        {metric("GPU-Leistung",fmt(h?.gpu_power_w," W",1))}
        {metric("Akkuleistung",fmt(h?.battery_power_w," W",1))}
        {metric("VRAM / RAM",fmt(h?.vram_used_mib," MiB")+" / "+fmt(h?.ram_used_mib," MiB"))}
      </PanelSection>
      <PanelSection title="Realism · FSR-Hardwaretest">
        {info("Spiele schließen und Messung stoppen. Lädt die offiziellen AMD-Bibliotheken, nutzt einen separaten Proton-Prefix. Kein Spiel wird verändert. 24 Kompatibilitätsframes, danach GPU-Zeitmessung bei 1280 × 800, 1120 × 1080 und 1600 × 900 (jeweils reines FSR und FSR mit Modell, 36 weitere Frames); technische Testergebnisse werden über die bestehende private GitHub-Verbindung übertragen. Keine vollständigen Logs.")}
        {metric("Status",({idle:"Bereit",running:"Läuft",complete:"Bestanden",failed:"Fehlgeschlagen",cancelled:"Abgebrochen"} as Record<string,string>)[s?.fsr_benchmark?.state??"idle"]??"Unbekannt")}
        {s?.fsr_benchmark?.progress&&info(s.fsr_benchmark.progress)}
        {metric("FSR-GitHub-Upload",({idle:"Noch kein Bericht",waiting_connection:"Warte auf private Verbindung",pending:"Ausstehend",retry:"Erneuter Versuch",uploaded:"Bestätigt"} as Record<string,string>)[s?.fsr_benchmark?.upload_state??"idle"]??"Unbekannt")}
        {metric("FSR-Berichte offen / übertragen",(s?.fsr_benchmark?.pending??0)+" / "+(s?.fsr_benchmark?.uploaded??0))}
        {s?.fsr_benchmark?.state==="running"?btn("FSR-Test abbrechen",()=>void action(async()=>{await stopFsrBenchmark();setS(await status());}),busy):btn("FSR-Hardwaretest starten",()=>void action(async()=>{const r=await startFsrBenchmark(true);if(r!=="started")setError(r==="close_games"?"Bitte alle Spiele schließen und die Messung stoppen.":"FSR-Test nicht verfügbar.");setS(await status());}),busy||!s?.fsr_benchmark?.ready||!!s?.session||!!s?.recording||s?.realism_benchmark?.state==="running")}
        {s?.fsr_benchmark?.report_available&&btn("FSR-Bericht kopieren",()=>void action(async()=>{const v=await exportFsrBenchmark();if(!await copy(v))setReport(v);}),busy)}
      </PanelSection>
      <PanelSection title="Realism · Modellvergleich (experimentell)">
        {info("Alle Spiele schließen und die Messung stoppen. Vier Modelle, je zwei 800p-Messungen. Kein Spiel wird verändert. Nur technische Messwerte werden wie bisher privat übertragen.")}
        {metric("Status",({idle:"Bereit",running:"Läuft",complete:"Abgeschlossen",failed:"Fehlgeschlagen",cancelled:"Abgebrochen"} as Record<string,string>)[s?.realism_benchmark?.state??"idle"]??"Unbekannt")}
        {s?.realism_benchmark?.progress&&info(s.realism_benchmark.progress)}
        {metric("GitHub-Upload",({idle:"Noch kein Bericht",waiting_connection:"Warte auf private Verbindung",pending:"Ausstehend",retry:"Erneuter Versuch",uploaded:"Bestätigt"} as Record<string,string>)[s?.realism_benchmark?.upload_state??"idle"]??"Unbekannt")}
        {metric("Übertragene Tests",s?.realism_benchmark?.uploaded??0)}
        {!s?.realism_benchmark?.ready&&info("Verifiziertes Testpaket fehlt.")}
        {s?.realism_benchmark?.state==="running"?btn("Hardwaretest abbrechen",()=>void action(async()=>{await stopRealismBenchmark();setS(await status());}),busy):btn("Hardwaretest starten · Spiele geschlossen",()=>void action(async()=>{const r=await startRealismBenchmark(true);if(r!=="started")setError(r==="close_games"?"Bitte alle Spiele schließen und die laufende Messung stoppen.":"Hardwaretest nicht verfügbar.");setS(await status());}),busy||!s?.realism_benchmark?.ready||!!s?.session||!!s?.recording)}
        {s?.realism_benchmark?.report_available&&btn("Hardwarebericht kopieren",()=>void action(async()=>{const v=await exportRealismBenchmark();if(!await copy(v))setReport(v);}),busy)}
        {report&&<PanelSectionRow><div style={{...note,maxHeight:120,overflowY:"auto",userSelect:"text"}}>{report}</div></PanelSectionRow>}
      </PanelSection>
      <PanelSection title="Übertragung">
        {metric("GitHub",connected?(s?.sync_error?"Fehler":s?.sync_verified?"Verbunden · bestätigt":"Verbunden"):"Nur lokal")}
        {metric("Hintergrunddienst",!connected?"Aus":s?.sync_worker_active?"Aktiv":"Nicht aktiv")}
        {metric("Berichte",s?.sync_total??"–")}
        {metric("Offen",s?.sync_pending??"–")}
        {metric("Lokal bestätigt",s?.sync_total==null?"–":s?.sync_count??0)}
        {metric("Laufend / nicht übertragbar",s?.sync_other??"–")}
        {s?.sync_error&&info(errorText(s.sync_error))}
        {info("Fertige Abschnitte alle 10 Min. und bei Fokuswechsel / Stopp. Upload auch bei geschlossenem Menü.")}
        {btn(connected?"Einstellungen · GitHub":"GitHub einrichten",()=>navigate("sync"),busy)}
        {btn("Erweiterte Einstellungen",()=>navigate("graphics"),busy)}
      </PanelSection>
    </>}
    {page==="performance"&&<PanelSection title="Performance">
      {metric("Steam-App",t?.app_id??"–")}
      {metric("Sitzung",fmt(t?.duration_s," s"))}
      {metric("FPS",fmt(t?.recent_fps,"",1))}
      {metric("P95 (Obergrenze)",fmt(t?.p95_ms_upper_bin," ms"))}
      {metric("Messwerte",t?.sample_count??0)}
      {metric("Über 50 ms",t?.over_50ms??0)}
      {metric("GPU-Last",fmt(h?.gpu_busy_pct," %"))}
      {metric("GPU-Takt",fmt(h?.gpu_clock_mhz," MHz"))}
      {metric("GPU-Temperatur",fmt(h?.gpu_temp_c," °C"))}
      {metric("CPU-Last",fmt(h?.cpu_busy_pct," %"))}
      {metric("CPU-Takt",fmt(h?.cpu_freq_mhz," MHz"))}
      {metric("CPU-Temperatur",fmt(h?.cpu_temp_c," °C"))}
      {metric("RAM",fmt(h?.ram_used_mib," MiB"))}
      {metric("VRAM",fmt(h?.vram_used_mib," MiB"))}
      {metric("GPU-Leistung",fmt(h?.gpu_power_w," W",1))}
      {metric("Akkuleistung",fmt(h?.battery_power_w," W",1))}
      {info("FPS aus Gamescope-Messwerten. Nicht verfügbare Sensoren: –.")}
      {btn("Berichte kopieren",exportNow,busy||!s)}
      {report&&<PanelSectionRow><div style={{...note,maxHeight:120,overflowY:"auto",userSelect:"text"}}>{report}</div></PanelSectionRow>}
    </PanelSection>}
    {page==="graphics"&&<>
      <PanelSection title="Bildanalyse">
        {info("Optional · nur bei ausreichender Speicherreserve; normale Messung benötigt keine Bildaufnahme.")}
        <PanelSectionRow><ToggleField label="Bildanalyse" checked={s?.image_analysis??false} disabled={busy||!s} onChange={toggleImage}/></PanelSectionRow>
        {info("Alle 2 Min. Bildstatistik. Keine Bilddateien im Bericht. Kann kurz Leistung kosten.")}
        {metric("Bildproben",g?.image_samples??0)}
        {g?.error&&info(errorText(g.error))}
        {metric("HDR-fähig",yes(g?.display?.hdr_supported))}
        {metric("VRR-fähig",yes(g?.display?.vrr_supported))}
        {metric("Unterstützte Hz",g?.display?.supported_refresh_hz?.join(", ")||"–")}
      </PanelSection>
      <PanelSection title="Renderadapter">
        {metric("Paket",s?.adapter_package==="bundled"?"Enthalten (x64)":s?.adapter_package==="missing"?"Fehlt":s?.adapter_package?"Ungültig / unvollständig":"–")}
        {metric("Spielverbindung",g?.adapter_state==="live"?"Live · Metadaten":g?.adapter_state==="stale"?"Keine neuen Daten":g?.adapter_state==="waiting"?"Warte auf Adapter":"Kein aktives Spiel")}
        {metric("Letzte neue Probe",fmt(g?.adapter_age_s," s"))}
        {metric("Proben im Abschnitt",g?.bridge_samples??0)}
        {metric("API",g?.adapter_state==="live"?a?.api??"–":"–")}
        {metric("Ausgabe",g?.adapter_state==="live"&&a?.output_width&&a?.output_height?`${a.output_width} × ${a.output_height}`:"–")}
        {g?.adapter_state==="live"&&a?.producer==="fsr_dispatch"&&<>
          {metric("Quelle","OptiScaler · FFX")}
          {metric("Renderauflösung",a.render_width&&a.render_height?`${a.render_width} × ${a.render_height}`:"–")}
          {metric("Upscaling-Ziel",a.upscale_width&&a.upscale_height?`${a.upscale_width} × ${a.upscale_height}`:"–")}
          {metric("Tiefenpuffer",yes(a.buffers?.depth))}
          {metric("Bewegungsvektoren",yes(a.buffers?.motion))}
          {metric("Belichtungspuffer",yes(a.buffers?.exposure))}
          {metric("Reactive Mask",yes(a.buffers?.reactive))}
          {info("Pufferverfügbarkeit, keine Messung der Inhalte.")}
        </>}
        {metric("Farbraum",g?.adapter_state==="live"?a?.color_encoding??"–":"–")}
        {metric("Texturgruppen",g?.adapter_state==="live"?g?.catalog_count??0:"–")}
        {metric("Tiefenkandidat",g?.adapter_state!=="live"||a?.depth_candidate_bound===undefined?"–":a.depth_candidate_bound?"Unbestätigt":"Nicht beobachtet")}
        {btn(live?"Grafikadapter verwalten":"Erweiterte Grafikdaten aktivieren",()=>navigate("adapter"),busy||!s)}
        {info("Zusätzliche Grafikdaten; kein aktiver Realism-Effekt.")}
      </PanelSection>
    </>}
    {page==="adapter"&&<>
      <PanelSection title="Erweiterte Grafikdaten">
        {info("The Witcher 3 · "+(target?.mode??"automatische Erkennung"))}
        {!scan&&info(busy?"Spiel wird geprüft …":"Spielprüfung nicht abgeschlossen.")}
        {scan&&scan.state!=="found"&&info("Spiel konnte nicht eindeutig gefunden werden: "+scanLabel(scan.state)+".")}
        {scan?.state==="found"&&!target&&info("Keine passende Spielversion gefunden.")}
        {live&&info("Aktiv. Erweiterte Grafikdaten kommen an. Du kannst weiterspielen.")}
        {opti==="checking"&&info("OptiScaler-Kompatibilität wird geprüft …")}
        {opti==="inactive_connection"&&info("Es werden keine erweiterten OptiScaler-Daten empfangen. FPS und Frametime bleiben unabhängig davon messbar.")}
        {optiReady&&<>
          {info(opti==="ready"?"Kompatibler DeckBild-OptiScaler erkannt. Keine weiteren Grafikmodifikationen notwendig.":opti==="already_configured"?"OptiScaler verbunden. Starte das Spiel und aktiviere die Aufzeichnung.":opti==="inactive_connection"?"Die Testbibliothek wurde entfernt oder gewechselt. Die alte Verbindung kann entfernt werden.":"Der bisherige Verbindungspfad stimmt nicht mehr. Verbindung einmal entfernen und neu einrichten.")}
          {opti==="ready"&&running&&info("Spiel vollständig beenden, um die Grafikdatenerfassung einzurichten.")}
          {opti==="ready"&&btn("Grafikdaten aktivieren",()=>changeOpti("connect"),busy)}
          {opti!=="ready"&&<>
            {info("Spiel vor dem Entfernen vollständig schließen. Die tatsächliche Prozessprüfung erfolgt beim Klick; alte Messdaten blockieren die Aktion nicht.")}
            {btn("OptiScaler-Verbindung entfernen",()=>changeOpti("disconnect"),busy)}
          </>}
        </>}
        {opti==="compatible_build_missing"&&!live&&info(target?.state==="proxy_present"?"Die installierte Grafikbibliothek besitzt keine freigegebene Lab-Messschnittstelle. Realism allein liefert keine erweiterten Lab-Daten. Das Grafikprofil bleibt unverändert.":"Kein freigegebener OptiScaler-Messadapter installiert. Spielstandard kann weiterhin ohne Grafikmodifikation gemessen werden.")}
        {opti==="other_adapter_present"&&info("Zuerst den bestehenden Lab-ReShade-Adapter entfernen, wenn du den direkten OptiScaler-Weg verwenden möchtest.")}
        {target&&!live&&!optiReady&&<>
          {target.addon_present&&info(target.bridge_configured?"Adapter eingerichtet. Starte das Spiel; Lab prüft die Verbindung automatisch.":"Adapter vorhanden. Bei dieser älteren Installation wird noch eine Startoption benötigt.")}
          {!target.addon_present&&target.addon_managed&&info("Eine frühere Einrichtung wurde unterbrochen. Entferne den Einrichtungsrest und versuche es erneut.")}
          {!target.addon_present&&!target.addon_managed&&target.state!=="reshade_candidate"&&opti!=="compatible_build_missing"&&info(target.state==="proxy_present"?"Eine andere Grafikmodifikation wurde gefunden, aber kein eindeutig erkennbares ReShade. Lab überschreibt sie nicht. Die normale Bildanalyse funktioniert weiterhin.":"ReShade wurde nicht vollständig erkannt. Der erweiterte Adapter benötigt ReShade mit Add-on-Unterstützung. Lab verändert deine Grafik nicht automatisch.")}
          {!target.addon_present&&target.state==="reshade_candidate"&&s?.adapter_package!=="bundled"&&info("Das Adapterpaket fehlt oder ist beschädigt. Bitte Lab aktualisieren.")}
          {canInstall&&running&&info("Bitte The Witcher 3 vollständig beenden. Danach kannst du den Adapter installieren.")}
          {canInstall&&!running&&<>
            {info("Spiel vollständig schließen. Es werden nur der Lab-Adapter und seine Verbindungseinstellung hinzugefügt. Steam-Startoptionen und vorhandene Grafikdateien bleiben erhalten. ReShade muss Add-ons unterstützen.")}
            {btn("Grafikadapter installieren",()=>manage(target.mode,"install"),busy)}
          </>}
        </>}
        {installResult&&info(installResult)}
        {target?.addon_present&&!target.bridge_configured&&!live&&!launchOpen&&btn("Startoption vorbereiten",()=>{setLaunchKind("add");setLaunchOpen(true);},busy)}
        {launchOpen&&<>
          {info(launchKind==="remove"?"Letzter Schritt: Lab-Eintrag aus den Steam-Startoptionen entfernen.":"Letzter Schritt: Lab-Eintrag zu den Steam-Startoptionen hinzufügen.")}
          {info("Steam → The Witcher 3 → Eigenschaften → Startoptionen. Falls dort bereits Text steht, übernimm ihn vollständig hier.")}
          <PanelSectionRow><TextField label="Vorhandene Startoptionen" value={currentLaunch} disabled={busy} onChange={e=>{setCurrentLaunch(e.target.value);setLaunchPlanState("");setLaunch("");}}/></PanelSectionRow>
          {btn(currentLaunch.trim()?(launchKind==="remove"?"Lab-Eintrag entfernen":"Optionen sicher ergänzen"):"Steam-Startoptionen sind leer",()=>makeLaunchPlan(launchKind),busy)}
          {launchPlanState==="unsupported"&&info("Diese Startoptionen benötigen eine manuelle Prüfung. Nichts wurde verändert.")}
          {launchPlanState==="conflict"&&info("Ein anderer Lab-Eintrag ist vorhanden. Nichts wurde verändert.")}
          {launchPlanState==="unchanged"&&info("Keine Änderung nötig.")}
          {launchPlanState==="ready"&&<>{info(launch||"(Leere Startoption)")}{btn("Vorschlag kopieren",()=>void action(async()=>{if(!await copy(launch))setError("Kopieren fehlgeschlagen.");}),busy)}{info("Den kopierten Text in Steam einfügen. Danach das Spiel starten.")}</>}
        </>}
        {btn("Erneut prüfen",()=>void action(refreshAdapter),busy||!s)}
        {scan&&btn("Prüfergebnis kopieren",()=>void action(async()=>{if(!await copy(JSON.stringify({state:scan.state,targets:scan.targets,package:s?.adapter_package,optiscaler:opti,result:installResult})))setError("Kopieren fehlgeschlagen.");}),busy)}
      </PanelSection>
      {scan?.targets.some(x=>x.addon_managed)&&<PanelSection title="Verwaltung">
        {!removeConfirm&&btn("Lab-Adapter entfernen …",()=>setRemoveConfirm(true),busy)}
        {removeConfirm&&<>
          {info("Spiel vollständig beenden. Nur die unveränderte Lab-Datei wird entfernt. Andere Grafikmodifikationen bleiben erhalten.")}
          {scan.targets.filter(x=>x.addon_managed).map(x=><PanelSectionRow key={x.mode}><ButtonItem layout="below" disabled={busy||running} onClick={()=>manage(x.mode,"remove")}>{x.mode} · Entfernung bestätigen</ButtonItem></PanelSectionRow>)}
          {btn("Abbrechen",()=>setRemoveConfirm(false),busy)}
        </>}
      </PanelSection>}
      <PanelSection>{btn("Zur Grafikdiagnose",()=>navigate("graphics"),busy)}</PanelSection>
    </>}
    {page==="sync"&&<PanelSection title="GitHub">
      {metric("Übertragung",connected?"Eingerichtet":"Aus")}
      {metric("Letzte Prüfung",!connected?"–":s?.sync_error?"Fehler":s?.sync_verified?"Bestätigt":"Noch nicht geprüft")}
      {metric("Hintergrunddienst",!connected?"Aus":s?.sync_worker_active?"Aktiv":"Nicht aktiv")}
      {metric("Berichte (letzte Prüfung)",s?.sync_total??"–")}
      {metric("Noch offen",s?.sync_pending??"–")}
      {metric("Lokal bestätigt",s?.sync_total==null?"–":s?.sync_count??0)}
      {metric("Laufend / nicht übertragbar",s?.sync_other??"–")}
      {metric("Letzter Versuch",s?.sync_last_attempt?new Date(s.sync_last_attempt*1000).toLocaleTimeString("de-DE",{hour:"2-digit",minute:"2-digit",second:"2-digit"}):"–")}
      {metric("Letzter erfolgreicher Kontakt",s?.sync_last_ok?new Date(s.sync_last_ok*1000).toLocaleTimeString("de-DE",{hour:"2-digit",minute:"2-digit",second:"2-digit"}):"–")}
      {connected&&btn("Jetzt prüfen / übertragen",()=>void action(async()=>setS(await syncNow())),busy)}
      {connected&&info("Übertragung läuft auch bei geschlossenem Menü. Ein fertiger Bericht je 30-Sekunden-Zyklus. Bestätigungen bleiben beim Neustart erhalten; die Anzeige bezieht sich auf lokal aufbewahrte Berichte, nicht den gesamten GitHub-Bestand.")}
      {s?.sync_error&&info(errorText(s.sync_error))}
      {info("Nur private Repositories. Technische Berichte, App-ID und Zeit werden übertragen.")}
      {connected?btn("Verbindung trennen",disconnect,busy):btn("Repository verbinden",()=>navigate("connect"),busy||!s)}
      {btn("Berichte kopieren",exportNow,busy||!s)}
      {report&&<PanelSectionRow><div style={{...note,maxHeight:120,overflowY:"auto",userSelect:"text"}}>{report}</div></PanelSectionRow>}
    </PanelSection>}
    {page==="connect"&&<PanelSection title="GitHub verbinden">
      {connected?<>
        {info("Privates Repository verbunden.")}
        {btn("Zur Übertragung",()=>navigate("sync"))}
      </>:<>
        {info("Mit dem iPhone anmelden. Nur das private Lab-Datenrepository freigeben.")}
        {device?.state==="waiting"?<>
          {info("Öffne github.com/login/device auf dem iPhone und gib diesen Code ein:")}
          <PanelSectionRow><div style={{display:"flex",justifyContent:"center",width:"100%"}}><DeviceQR/></div></PanelSectionRow>
          <PanelSectionRow><div style={{fontSize:24,fontWeight:700,textAlign:"center",letterSpacing:2,width:"100%"}}>{device.user_code}</div></PanelSectionRow>
          {metric("Gültig",fmt(device.expires_in," s"))}
          {info("Nur bestätigen, wenn GitHub deine eigene DeckBild-Lab-App anzeigt. Kein Token muss abgetippt werden.")}
          {btn("Anmeldung abbrechen",()=>void action(async()=>{await cancelDevice();setS(await status());}),busy)}
        </>:<>
          {device?.state&&device.state!=="idle"&&info(({app_not_configured:"GitHub App noch nicht eingerichtet",expired:"Code abgelaufen. Erneut anmelden.",denied:"Anmeldung abgelehnt",disabled:"Geräteanmeldung in GitHub App deaktiviert",repo_failed:"App hat keinen Zugriff auf das private Datenrepository",auth_failed:"Anmeldung fehlgeschlagen",start_failed:"Interner Anmeldefehler",client_invalid:"GitHub lehnt die Client ID ab",network_error:"Netzwerkverbindung zu GitHub fehlgeschlagen",tls_error:"TLS-Zertifikatsprüfung fehlgeschlagen",invalid_response:"GitHub-Antwort entspricht nicht dem erwarteten Gerätecode",github_rejected:"GitHub hat die Code-Anforderung abgelehnt",github_forbidden:"GitHub verweigert die Code-Anforderung (403)",github_http:"GitHub HTTP-Fehler",rate_limit:"GitHub-Anfragelimit erreicht"} as Record<string,string>)[device.state]??"")}
          {btn("Mit GitHub anmelden",()=>void action(async()=>{await startDevice();setS(await status());}),busy||!device?.available)}
          {!device?.available&&info("Geräteanmeldung benötigt einmalig die registrierte GitHub App.")}
        </>}
        {device?.state!=="waiting"&&btn(manual?"Token-Eingabe ausblenden":"Alternativ: Zugriffstoken",()=>setManual(v=>!v),busy)}
        {manual&&device?.state!=="waiting"&&<>
          <PanelSectionRow><TextField label="Repository" value={repo} onChange={e=>setRepo(e.target.value)} disabled={busy}/></PanelSectionRow>
          <PanelSectionRow><TextField label="Zugriffstoken" bIsPassword value={token} onChange={e=>setToken(e.target.value)} disabled={busy}/></PanelSectionRow>
          {info("Fine-grained Token nur für dieses Repo. Kein kurzer Zahlencode.")}
          {btn(busy?"Prüfe Verbindung …":"Verbinden",connect,busy||!repo.trim()||token.trim().length<16)}
        </>}
        {btn("Zurück",()=>navigate("sync"),busy)}
      </>}
    </PanelSection>}
  </>;
}
export default definePlugin(()=>({name:"DeckBild Lab",titleView:<div className={staticClasses.Title}>DeckBild Lab</div>,content:<Content/>,icon:<FaFlask/>}));
