import { ButtonItem, PanelSection, PanelSectionRow, ToggleField, TextField, staticClasses } from "@decky/ui";
import { callable, definePlugin, toaster } from "@decky/api";
import { useState, useEffect } from "react";
import { FaFlask } from "react-icons/fa";

// Fixed offline QR for https://github.com/login/device, 29 modules plus quiet zone.
const deviceQrRows=[533611135,273882177,391827037,390932573,390464605,273649473,534074751,1811968,11358057,307341119,255520967,218967432,444255738,3924001,533887092,175281032,143796971,317847064,430037825,431375800,100240225,488557824,156435071,387044673,166920285,400046941,387848797,155079745,200428927];
function DeviceQR(){return <svg role="img" aria-label="GitHub Geräteanmeldung QR-Code" viewBox="0 0 37 37" width="148" height="148" shapeRendering="crispEdges"><rect width="37" height="37" fill="white"/><path fill="black" d={deviceQrRows.map((row,y)=>Array.from({length:29},(_,x)=>(row>>>x)&1?`M${x+4} ${y+4}h1v1h-1z`:"").join("")).join("")}/></svg>;}

type Session = { app_id: number; duration_s: number; sample_count: number; fps_from_mean: number | null; recent_fps: number | null; p95_ms_upper_bin: number | null; over_50ms: number };
type DeviceLogin = {available:boolean;state:string;user_code:string|null;verification_uri:string;expires_in:number};
type Status = {adapter_package?:string;device_login:DeviceLogin; recording: boolean; session: Session | null; error: string | null; saved: number; effect: string; upload: string; sync_count:number; sync_error:string|null; sync_pending:number|null; sync_last_ok:number|null; sync_verified:boolean; hardware:Record<string,number>; image_analysis:boolean; graphics:{adapter_state?:string;adapter_age_s?:number|null;display:{hdr_supported?:boolean;vrr_supported?:boolean;supported_refresh_hz?:number[]};image_samples:number;bridge_samples:number;catalog_count:number;latest_adapter:{api?:string;output_width?:number;output_height?:number;color_encoding?:string;depth_candidate_bound?:boolean;depth_candidate_width?:number;depth_candidate_height?:number;producer?:string}|null;error:string|null} };
const status = callable<[],Status>("status");
const setRecording = callable<[enabled:boolean],Status>("set_recording");
const exportReports = callable<[],string>("export_reports");
const configureUpload=callable<[repo:string,token:string],{ok:boolean;error?:string}>("configure_upload");
const startDevice=callable<[],DeviceLogin>("start_device_login");
const cancelDevice=callable<[],DeviceLogin>("cancel_device_login");
const syncNow=callable<[],Status>("sync_now");
const disableUpload=callable<[],boolean>("disable_upload");
const setImageAnalysis=callable<[enabled:boolean],Status>("set_image_analysis");
const planLaunch=callable<[current:string,action:string],{state:string;options:string|null}>("plan_adapter_launch");
type AdapterScan={app_id:number;state:string;targets:{mode:string;state:string;proxies:string[];addon_present:boolean}[]};
const inspectGame=callable<[],AdapterScan>("inspect_adapter_game");
const manageGame=callable<[mode:string,action:string,confirmed:boolean],string>("manage_adapter_game");
const installLabel=(v:string)=>({installed:"Add-on installiert. Startoption noch erforderlich.",removed:"Lab-Add-on entfernt.",existing_file:"Datei oder Einrichtungsnachweis bereits vorhanden.",not_managed:"Keine von Lab verwaltete Installation.",changed_file:"Datei verändert – Entfernung verweigert.",custom_path:"Abweichender ReShade-Add-on-Pfad – keine Änderung.",package_unavailable:"Adapterpaket fehlt oder ungültig.",game_running:"Spiel vollständig beenden.",target_unavailable:"Spielordner nicht eindeutig.",reshade_required:"Vorhandenes ReShade erforderlich.",wrong_user:"Steam-Benutzer oder Dateirechte nicht eindeutig.",filesystem_conflict:"Dateikonflikt – Einrichtung gestoppt.",confirmation_required:"Bestätigung erforderlich."}[v]??"Unbekannter Status");
const scanLabel=(state:string)=>({not_found:"Nicht gefunden",home_unavailable:"Steam-Benutzer nicht erkannt",ambiguous:"Mehrere Installationen",exe_not_found:"Spiel-EXE fehlt",found:"Gefunden",reshade_candidate:"ReShade-Hinweise",proxy_present:"Grafik-DLL vorhanden",reshade_config_only:"Nur ReShade-Konfiguration",no_reshade_evidence:"Kein ReShade-Hinweis"}[state]??"Unbekannt");
const markIssue=callable<[kind:string],boolean>("mark_issue");
type Page = "home" | "performance" | "graphics" | "adapter" | "sync" | "connect";
const note={fontSize:12,lineHeight:"1.45",opacity:.78,overflowWrap:"anywhere" as const,minWidth:0};
function Metric({label,value}:{label:string;value:string|number}) {
  return <div style={{display:"flex",alignItems:"baseline",justifyContent:"space-between",gap:8,width:"100%",minWidth:0,fontSize:13,lineHeight:"1.45"}}><span style={{opacity:.75,minWidth:0,overflowWrap:"anywhere"}}>{label}</span><span style={{textAlign:"right",minWidth:0,overflowWrap:"anywhere",fontWeight:600}}>{value}</span></div>;
}
const fmt=(v:number|null|undefined,unit="",digits=0)=>typeof v==="number"&&Number.isFinite(v)?v.toFixed(digits)+unit:"–";
const yes=(v:boolean|undefined)=>v===undefined?"–":v?"Ja":"Nein";
const errorText=(e:string|null|undefined)=>({gamescope_unavailable:"Gamescope-Messung nicht verfügbar",gamescope_disconnected:"Gamescope getrennt",worker_timeout:"Messdienst antwortet nicht",worker_restart:"Messdienst startet neu",collector_error:"Messdienstfehler",invalid_worker_data:"Ungültige Messdaten",sync_failed:"Upload fehlgeschlagen",sync_auth:"Token abgelaufen oder ungültig",sync_permission_or_limit:"GitHub verweigert Zugriff oder begrenzt Anfragen",sync_repo_access:"Repository nicht erreichbar oder Token ohne Zugriff",sync_not_private:"Repository muss privat sein",sync_conflict:"Berichtskonflikt – keine Daten überschrieben",sync_rejected:"GitHub lehnt den Bericht ab",sync_rate_limit:"GitHub-Anfragelimit erreicht",sync_http:"GitHub-Anfrage fehlgeschlagen",sync_network:"Netzwerkverbindung fehlgeschlagen",sync_report_size:"Bericht überschreitet Größenlimit",sync_config:"Repository oder Token ungültig",decoder_unavailable:"Bilddecoder fehlt",capture_unavailable:"Bildaufnahme nicht verfügbar",capture_timeout:"Bildaufnahme abgelaufen",focus_changed:"Spielfokus gewechselt",capture_runtime_unavailable:"Temporärer Speicher fehlt",invalid_capture:"Ungültige Aufnahme",unsupported_capture:"Bildformat nicht unterstützt",invalid_dimensions:"Ungültige Bildgröße"}[e??""]??(e?"Diagnosefehler":""));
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
  const [launchReviewed,setLaunchReviewed]=useState(false);
  const [launchPlanState,setLaunchPlanState]=useState("");
  const makeLaunchPlan=(kind:string)=>void action(async()=>{const r=await planLaunch(currentLaunch,kind);setLaunchPlanState(r.state);setLaunch(r.options??"");});
  const [scan,setScan]=useState<AdapterScan|null>(null);
  const [installConfirm,setInstallConfirm]=useState(false);
  const [installResult,setInstallResult]=useState("");
  const manage=(mode:string,kind:string)=>void action(async()=>{const result=await manageGame(mode,kind,installConfirm);setInstallResult(installLabel(result));setInstallConfirm(false);setScan(await inspectGame());});
  const [report,setReport]=useState("");
  useEffect(()=>{
    let mounted=true,running=false;
    const refresh=async()=>{if(running)return;running=true;try{const next=await status();if(mounted){setS(next);setOffline(false);}}catch{if(mounted)setOffline(true);}finally{running=false;}};
    void refresh();const timer=setInterval(()=>void refresh(),2000);
    return ()=>{mounted=false;clearInterval(timer);};
  },[]);
  const navigate=(p:Page)=>{setError("");setToken("");setLaunch("");setCurrentLaunch("");setLaunchReviewed(false);setLaunchPlanState("");setReport("");setManual(false);setInstallConfirm(false);setInstallResult("");setPage(p);};
  const action=async(fn:()=>Promise<void>)=>{setBusy(true);setError("");try{await fn();}catch{setError("Aktion fehlgeschlagen. Bitte erneut versuchen.");}finally{setBusy(false);}};
  const toggle=(v:boolean)=>void action(async()=>setS(await setRecording(v)));
  const toggleImage=(v:boolean)=>void action(async()=>setS(await setImageAnalysis(v)));
  const copy=async(value:string)=>{try{await navigator.clipboard.writeText(value);toaster.toast({title:"DeckBild Lab",body:"Kopiert"});return true;}catch{return false;}};
  const exportNow=()=>void action(async()=>{const v=await exportReports();if(!await copy(v))setReport(v);});
  const connect=()=>void action(async()=>{
    const result=await configureUpload(repo.trim(),token.trim());setToken("");
    if(result.ok){setS(await status());navigate("sync");toaster.toast({title:"DeckBild Lab",body:"Privates Repository verbunden"});}
    else setError(errorText(result.error)||"Verbindung fehlgeschlagen.");
  });
  const disconnect=()=>void action(async()=>{await disableUpload();setS(await status());});
  const marker=(kind:string)=>void action(async()=>{const ok=await markIssue(kind);toaster.toast({title:"DeckBild Lab",body:ok?"Markierung gespeichert":"Keine aktive Sitzung oder Limit erreicht"});});
  const t=s?.session,h=s?.hardware,g=s?.graphics,a=g?.latest_adapter;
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
      <PanelSection title="Aufzeichnung">
        <PanelSectionRow><ToggleField label="Automatisch erfassen" checked={s?.recording??false} disabled={busy||!s} onChange={toggle}/></PanelSectionRow>
        {metric("Status",s?.recording?(t?"Aktiv":"Warte auf Spiel"):"Aus")}
        {s?.error&&info(errorText(s.error))}
        {metric("FPS",fmt(t?.recent_fps,"",1))}
        {metric("GPU",fmt(h?.gpu_busy_pct," %"))}
        {metric("Berichte",s?.saved??0)}
        {info("Aufzeichnung bleibt nach Neustart aktiv.")}
      </PanelSection>
      <PanelSection title="Diagnose">
        {btn("Performance",()=>navigate("performance"))}
        {btn("Grafik",()=>navigate("graphics"))}
        {btn(connected?"GitHub · verbunden":"GitHub · einrichten",()=>navigate("sync"))}
      </PanelSection>
      <PanelSection title="Markierungen">
        {btn("Ruckler",()=>marker("stutter"),busy||!t)}
        {btn("Bildfehler",()=>marker("visual_issue"),busy||!t)}
      </PanelSection>
      <PanelSection>{info("Realism: noch kein aktiver Spieleffekt. · v0.4.8")}</PanelSection>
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
        {metric("Farbraum",g?.adapter_state==="live"?a?.color_encoding??"–":"–")}
        {metric("Texturgruppen",g?.adapter_state==="live"?g?.catalog_count??0:"–")}
        {metric("Tiefenkandidat",g?.adapter_state!=="live"||a?.depth_candidate_bound===undefined?"–":a.depth_candidate_bound?"Unbestätigt":"Nicht beobachtet")}
        {btn("Adapter einrichten",()=>navigate("adapter"),busy||!s)}
        {info("Metadaten sind keine Rohpuffer. Live bedeutet neue, lokal empfangene Proben, keine verifizierte Shaderwirkung.")}
      </PanelSection>
    </>}
    {page==="adapter"&&<>
      <PanelSection title="Adapter einrichten">
        {btn("The Witcher 3 prüfen",()=>void action(async()=>setScan(await inspectGame())),busy||!s)}
        {scan&&metric("Spielinstallation",scanLabel(scan.state))}
        {scan?.targets.map(t=><PanelSectionRow key={t.mode}><div style={note}><strong>{t.mode}: {scanLabel(t.state)}</strong><div>DLL: {t.proxies.join(", ")||"Keine erkannt"}</div><div>Lab-Add-on im Spielordner: {t.addon_present?"Vorhanden":"Nicht gefunden"}</div></div></PanelSectionRow>)}
        {scan&&info("Dateihinweise sind kein Nachweis für Add-on-API, aktive Grafik-API oder ReShade-Kompatibilität. Prüfung ändert nichts am Spiel.")}
        {!!scan?.targets.length&&<>
          {info("Nur bei geschlossenem Spiel. Installation setzt funktionierendes ReShade mit Add-on-Unterstützung und Standard-Add-on-Ordner voraus. Keine Grafik-DLL oder Startoption wird geändert.")}
          <PanelSectionRow><ToggleField label="Spiel beendet; Voraussetzungen geprüft" checked={installConfirm} disabled={busy} onChange={setInstallConfirm}/></PanelSectionRow>
          {scan.targets.map(t=><PanelSectionRow key={"manage"+t.mode}><div style={{width:"100%"}}><ButtonItem layout="below" disabled={busy||!installConfirm||t.state!=="reshade_candidate"||t.addon_present||s?.adapter_package!=="bundled"} onClick={()=>manage(t.mode,"install")}>{t.mode} · Add-on installieren</ButtonItem><ButtonItem layout="below" disabled={busy||!installConfirm} onClick={()=>manage(t.mode,"remove")}>{t.mode} · Lab-Add-on entfernen</ButtonItem></div></PanelSectionRow>)}
        </>}
        {installResult&&info(installResult)}
        {info("Startoptionen: Vorhandene Steam-Startoptionen vollständig einfügen. Nur wenn dort nichts steht, Feld leer lassen. Lab erstellt einen Vorschlag; Steam wird nicht verändert.")}
        <PanelSectionRow><TextField label="Aktuelle Startoptionen" value={currentLaunch} disabled={busy} onChange={e=>{setCurrentLaunch(e.target.value);setLaunchReviewed(false);setLaunchPlanState("");setLaunch("");}}/></PanelSectionRow>
        <PanelSectionRow><ToggleField label="Vollständige Startoptionen übernommen" checked={launchReviewed} disabled={busy} onChange={v=>{setLaunchReviewed(v);setLaunchPlanState("");setLaunch("");}}/></PanelSectionRow>
        {btn("Startoption ergänzen",()=>makeLaunchPlan("add"),busy||!s||!launchReviewed)}
        {btn("Lab-Startoption entfernen",()=>makeLaunchPlan("remove"),busy||!s||!launchReviewed)}
        {launchPlanState==="unsupported"&&info("Komplexe Startoption – bitte manuell prüfen. Nichts verändert.")}
        {launchPlanState==="conflict"&&info("Widersprüchliche Lab-Startoption – bitte manuell prüfen.")}
        {launchPlanState==="unchanged"&&info("Keine Änderung erforderlich.")}
        {launchPlanState==="ready"&&<>{info(launch||"(Leere Startoption)")}{btn("Vorschlag kopieren",()=>void action(async()=>{if(!await copy(launch))setError("Kopieren fehlgeschlagen.");}),busy)}</>}
        {info("Das Add-on wird mit Lab ausgeliefert. Ein kompatibles ReShade mit Add-on-Unterstützung ist weiterhin erforderlich. Nur explizite Installation oder Entfernung.")}
        {info("Vorschlag in Steam unter Eigenschaften → Startoptionen einfügen. Startoption erst bei eingerichtetem Add-on verwenden.")}
      </PanelSection>
      <PanelSection>{btn("Zur Grafikdiagnose",()=>navigate("graphics"),busy)}</PanelSection>
    </>}
    {page==="sync"&&<PanelSection title="GitHub">
      {metric("Übertragung",connected?"Eingerichtet":"Aus")}
      {metric("Letzte Prüfung",!connected?"–":s?.sync_error?"Fehler":s?.sync_verified?"Bestätigt":"Noch nicht geprüft")}
      {metric("Berichte offen",s?.sync_pending??"–")}
      {metric("Bestätigte Berichte seit Start",s?.sync_count??0)}
      {metric("Letzter Erfolg",s?.sync_last_ok?new Date(s.sync_last_ok*1000).toLocaleTimeString("de-DE",{hour:"2-digit",minute:"2-digit"}):"–")}
      {connected&&btn("Jetzt prüfen / übertragen",()=>void action(async()=>setS(await syncNow())),busy)}
      {connected&&info("Prüft die private Verbindung oder überträgt den nächsten fertigen Bericht. Erst ein bestätigter Bericht belegt Schreibzugriff.")}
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
