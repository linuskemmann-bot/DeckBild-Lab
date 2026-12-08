const manifest = {"name":"DeckBild Lab"};
const API_VERSION = 2;
const internalAPIConnection = window.__DECKY_SECRET_INTERNALS_DO_NOT_USE_OR_YOU_WILL_BE_FIRED_deckyLoaderAPIInit;
if (!internalAPIConnection) {
    throw new Error('[@decky/api]: Failed to connect to the loader as as the loader API was not initialized. This is likely a bug in Decky Loader.');
}
let api;
try {
    api = internalAPIConnection.connect(API_VERSION, manifest.name);
}
catch {
    api = internalAPIConnection.connect(1, manifest.name);
    console.warn(`[@decky/api] Requested API version ${API_VERSION} but the running loader only supports version 1. Some features may not work.`);
}
if (api._version != API_VERSION) {
    console.warn(`[@decky/api] Requested API version ${API_VERSION} but the running loader only supports version ${api._version}. Some features may not work.`);
}
const callable = api.callable;
const toaster = api.toaster;
const definePlugin = (fn) => {
    return (...args) => {
        return fn(...args);
    };
};

var DefaultContext = {
  color: undefined,
  size: undefined,
  className: undefined,
  style: undefined,
  attr: undefined
};
var IconContext = SP_REACT.createContext && /*#__PURE__*/SP_REACT.createContext(DefaultContext);

var _excluded = ["attr", "size", "title"];
function _objectWithoutProperties(source, excluded) { if (source == null) return {}; var target = _objectWithoutPropertiesLoose(source, excluded); var key, i; if (Object.getOwnPropertySymbols) { var sourceSymbolKeys = Object.getOwnPropertySymbols(source); for (i = 0; i < sourceSymbolKeys.length; i++) { key = sourceSymbolKeys[i]; if (excluded.indexOf(key) >= 0) continue; if (!Object.prototype.propertyIsEnumerable.call(source, key)) continue; target[key] = source[key]; } } return target; }
function _objectWithoutPropertiesLoose(source, excluded) { if (source == null) return {}; var target = {}; for (var key in source) { if (Object.prototype.hasOwnProperty.call(source, key)) { if (excluded.indexOf(key) >= 0) continue; target[key] = source[key]; } } return target; }
function _extends() { _extends = Object.assign ? Object.assign.bind() : function (target) { for (var i = 1; i < arguments.length; i++) { var source = arguments[i]; for (var key in source) { if (Object.prototype.hasOwnProperty.call(source, key)) { target[key] = source[key]; } } } return target; }; return _extends.apply(this, arguments); }
function ownKeys(e, r) { var t = Object.keys(e); if (Object.getOwnPropertySymbols) { var o = Object.getOwnPropertySymbols(e); r && (o = o.filter(function (r) { return Object.getOwnPropertyDescriptor(e, r).enumerable; })), t.push.apply(t, o); } return t; }
function _objectSpread(e) { for (var r = 1; r < arguments.length; r++) { var t = null != arguments[r] ? arguments[r] : {}; r % 2 ? ownKeys(Object(t), true).forEach(function (r) { _defineProperty(e, r, t[r]); }) : Object.getOwnPropertyDescriptors ? Object.defineProperties(e, Object.getOwnPropertyDescriptors(t)) : ownKeys(Object(t)).forEach(function (r) { Object.defineProperty(e, r, Object.getOwnPropertyDescriptor(t, r)); }); } return e; }
function _defineProperty(obj, key, value) { key = _toPropertyKey(key); if (key in obj) { Object.defineProperty(obj, key, { value: value, enumerable: true, configurable: true, writable: true }); } else { obj[key] = value; } return obj; }
function _toPropertyKey(t) { var i = _toPrimitive(t, "string"); return "symbol" == typeof i ? i : i + ""; }
function _toPrimitive(t, r) { if ("object" != typeof t || !t) return t; var e = t[Symbol.toPrimitive]; if (void 0 !== e) { var i = e.call(t, r); if ("object" != typeof i) return i; throw new TypeError("@@toPrimitive must return a primitive value."); } return ("string" === r ? String : Number)(t); }
function Tree2Element(tree) {
  return tree && tree.map((node, i) => /*#__PURE__*/SP_REACT.createElement(node.tag, _objectSpread({
    key: i
  }, node.attr), Tree2Element(node.child)));
}
function GenIcon(data) {
  return props => /*#__PURE__*/SP_REACT.createElement(IconBase, _extends({
    attr: _objectSpread({}, data.attr)
  }, props), Tree2Element(data.child));
}
function IconBase(props) {
  var elem = conf => {
    var {
        attr,
        size,
        title
      } = props,
      svgProps = _objectWithoutProperties(props, _excluded);
    var computedSize = size || conf.size || "1em";
    var className;
    if (conf.className) className = conf.className;
    if (props.className) className = (className ? className + " " : "") + props.className;
    return /*#__PURE__*/SP_REACT.createElement("svg", _extends({
      stroke: "currentColor",
      fill: "currentColor",
      strokeWidth: "0"
    }, conf.attr, attr, svgProps, {
      className: className,
      style: _objectSpread(_objectSpread({
        color: props.color || conf.color
      }, conf.style), props.style),
      height: computedSize,
      width: computedSize,
      xmlns: "http://www.w3.org/2000/svg"
    }), title && /*#__PURE__*/SP_REACT.createElement("title", null, title), props.children);
  };
  return IconContext !== undefined ? /*#__PURE__*/SP_REACT.createElement(IconContext.Consumer, null, conf => elem(conf)) : elem(DefaultContext);
}

// THIS FILE IS AUTO GENERATED
function FaFlask (props) {
  return GenIcon({"attr":{"viewBox":"0 0 448 512"},"child":[{"tag":"path","attr":{"d":"M437.2 403.5L320 215V64h8c13.3 0 24-10.7 24-24V24c0-13.3-10.7-24-24-24H120c-13.3 0-24 10.7-24 24v16c0 13.3 10.7 24 24 24h8v151L10.8 403.5C-18.5 450.6 15.3 512 70.9 512h306.2c55.7 0 89.4-61.5 60.1-108.5zM137.9 320l48.2-77.6c3.7-5.2 5.8-11.6 5.8-18.4V64h64v160c0 6.9 2.2 13.2 5.8 18.4l48.2 77.6h-172z"},"child":[]}]})(props);
}

// Fixed offline QR for https://github.com/login/device, 29 modules plus quiet zone.
const deviceQrRows = [533611135, 273882177, 391827037, 390932573, 390464605, 273649473, 534074751, 1811968, 11358057, 307341119, 255520967, 218967432, 444255738, 3924001, 533887092, 175281032, 143796971, 317847064, 430037825, 431375800, 100240225, 488557824, 156435071, 387044673, 166920285, 400046941, 387848797, 155079745, 200428927];
function DeviceQR() { return SP_JSX.jsxs("svg", { role: "img", "aria-label": "GitHub Ger\u00E4teanmeldung QR-Code", viewBox: "0 0 37 37", width: "148", height: "148", shapeRendering: "crispEdges", children: [SP_JSX.jsx("rect", { width: "37", height: "37", fill: "white" }), SP_JSX.jsx("path", { fill: "black", d: deviceQrRows.map((row, y) => Array.from({ length: 29 }, (_, x) => (row >>> x) & 1 ? `M${x + 4} ${y + 4}h1v1h-1z` : "").join("")).join("") })] }); }
const status = callable("status");
const startFsrBenchmark = callable("start_fsr_benchmark");
const stopFsrBenchmark = callable("stop_fsr_benchmark");
const exportFsrBenchmark = callable("export_fsr_benchmark");
const startRealismBenchmark = callable("start_realism_benchmark");
const stopRealismBenchmark = callable("stop_realism_benchmark");
const exportRealismBenchmark = callable("export_realism_benchmark");
const setRecording = callable("set_recording");
const startMeasurement = callable("start_measurement");
const exportReports = callable("export_reports");
const configureUpload = callable("configure_upload");
const startDevice = callable("start_device_login");
const cancelDevice = callable("cancel_device_login");
const syncNow = callable("sync_now");
const disableUpload = callable("disable_upload");
const setImageAnalysis = callable("set_image_analysis");
const planLaunch = callable("plan_adapter_launch");
const inspectGame = callable("inspect_adapter_game");
const manageGame = callable("manage_adapter_game");
const optiAdapter = callable("optiscaler_adapter");
const installLabel = (v) => ({ installed: "Add-on installiert. Startoption noch erforderlich.", installed_auto: "Fertig. Starte The Witcher 3. Lab prüft die Verbindung automatisch.", removed_auto: "Lab-Adapter entfernt. Deine übrige Grafik bleibt unverändert.", removed: "Lab-Add-on entfernt.", existing_file: "Datei oder Einrichtungsnachweis bereits vorhanden.", not_managed: "Keine von Lab verwaltete Installation.", changed_file: "Datei verändert – Entfernung verweigert.", custom_path: "Abweichender ReShade-Add-on-Pfad – keine Änderung.", package_unavailable: "Adapterpaket fehlt oder ungültig.", game_running: "Spiel vollständig beenden.", target_unavailable: "Spielordner nicht eindeutig.", reshade_required: "Vorhandenes ReShade erforderlich.", wrong_user: "Steam-Benutzer oder Dateirechte nicht eindeutig.", filesystem_conflict: "Dateikonflikt – Einrichtung gestoppt.", confirmation_required: "Bestätigung erforderlich." }[v] ?? "Unbekannter Status");
const scanLabel = (state) => ({ not_found: "Nicht gefunden", home_unavailable: "Steam-Benutzer nicht erkannt", ambiguous: "Mehrere Installationen", exe_not_found: "Spiel-EXE fehlt", found: "Gefunden", reshade_candidate: "ReShade-Hinweise", proxy_present: "Grafik-DLL vorhanden", reshade_config_only: "Nur ReShade-Konfiguration", no_reshade_evidence: "Kein ReShade-Hinweis" }[state] ?? "Unbekannt");
const note = { fontSize: 12, lineHeight: "1.45", opacity: .78, overflowWrap: "anywhere", minWidth: 0 };
function Metric({ label, value }) {
    return SP_JSX.jsxs("div", { style: { display: "flex", alignItems: "baseline", justifyContent: "space-between", gap: 8, width: "100%", minWidth: 0, fontSize: 13, lineHeight: "1.45" }, children: [SP_JSX.jsx("span", { style: { opacity: .75, minWidth: 0, overflowWrap: "anywhere" }, children: label }), SP_JSX.jsx("span", { style: { textAlign: "right", minWidth: 0, overflowWrap: "anywhere", fontWeight: 600 }, children: value })] });
}
const fmt = (v, unit = "", digits = 0) => typeof v === "number" && Number.isFinite(v) ? v.toFixed(digits) + unit : "–";
const yes = (v) => v === undefined ? "–" : v ? "Ja" : "Nein";
const errorText = (e) => ({ gamescope_unavailable: "Gamescope-Messung nicht verfügbar", gamescope_disconnected: "Gamescope getrennt", worker_timeout: "Messdienst antwortet nicht", worker_restart: "Messdienst startet neu", collector_error: "Messdienstfehler", invalid_worker_data: "Ungültige Messdaten", sync_failed: "Upload fehlgeschlagen", sync_auth: "Token abgelaufen oder ungültig", sync_permission_or_limit: "GitHub verweigert Zugriff oder begrenzt Anfragen", sync_repo_access: "Repository nicht erreichbar oder Token ohne Zugriff", sync_not_private: "Repository muss privat sein", sync_conflict: "Berichtskonflikt – keine Daten überschrieben", sync_rejected: "GitHub lehnt den Bericht ab", sync_rate_limit: "GitHub-Anfragelimit erreicht", sync_http: "GitHub-Anfrage fehlgeschlagen", sync_network: "Netzwerkverbindung fehlgeschlagen", sync_report_size: "Bericht überschreitet Größenlimit", sync_config: "Repository oder Token ungültig", decoder_unavailable: "Bilddecoder fehlt", capture_unavailable: "Bildaufnahme nicht verfügbar", capture_timeout: "Bildaufnahme abgelaufen", capture_memory_pressure: "Bildanalyse bei Speicherdruck ausgesetzt", focus_changed: "Spielfokus gewechselt", capture_runtime_unavailable: "Temporärer Speicher fehlt", invalid_capture: "Ungültige Aufnahme", unsupported_capture: "Bildformat nicht unterstützt", invalid_dimensions: "Ungültige Bildgröße" }[e ?? ""] ?? (e ? "Diagnosefehler" : ""));
// Inserted into the exact qualified 0.4.29 Decky frontend bundle.
// Reuses its native Decky API, components and existing device authentication.
// Inserted into the exact qualified 0.4.29 Decky frontend bundle.
// Reuses its native Decky API, components and existing device authentication.
const confirmMeasurement=callable("confirm_measurement");
const cancelMeasurement=callable("cancel_measurement");
const restoreMeasurementProfile=callable("restore_measurement_profile");
function fixedLaunchOptions() {
    return new Promise((resolve,reject)=>{
        let subscription, done=false;
        const end=(fn,value)=>{if(done)return;done=true;clearTimeout(timer);subscription?.unregister();fn(value);};
        const timer=setTimeout(()=>end(reject,Error("Steam antwortet nicht.")),5000);
        try {
            subscription=SteamClient.Apps.RegisterForAppDetails(292030,details=>{
                if(typeof details?.strLaunchOptions==="string")end(resolve,details.strLaunchOptions);
                else if(details&&details.unAppID===292030)end(resolve,"");
            });
            if(done)subscription?.unregister();
        } catch(e){end(reject,e);}
    });
}
async function fixedWriteOptions(before,next) {
    if(typeof next!=="string"||(await fixedLaunchOptions())!==before)throw Error("Steam-Startoptionen wurden nebenbei geändert.");
    if(before===next)return before;
    await SteamClient.Apps.SetAppLaunchOptions(292030,next);
    for(let i=0;i<5;i++){
        await new Promise(resolve=>setTimeout(resolve,180));
        if((await fixedLaunchOptions())===next)return next;
    }
    throw Error("Steam hat die Startoptionen noch nicht bestätigt.");
}
async function fixedCleanup() {
    const before=await fixedLaunchOptions();
    const plan=await restoreMeasurementProfile(before,false);
    if(plan?.error||plan?.phase!=="restore_prepared")return plan;
    const verified=await fixedWriteOptions(before,plan.launch);
    return await restoreMeasurementProfile(verified,true);
}
const fixedLabels={idle:"Bereit",preparing:"FSR-Diagnoseprofil wird eingerichtet",prepared:"Steam-Bestätigung ausstehend",hardware:"Hardwaretest",fsr:"FSR-Test · drei Auflösungen",waiting_game:"Witcher 3 DX12 jetzt starten",gameplay:"Spielsitzung läuft",close_game:"Messdauer erreicht · Stopp möglich",finished:"Messung beendet",save_failed:"Bericht nicht vollständig gespeichert · erneut prüfen"};
const fixedErrors={game_running:"Hardwaretest bei laufendem Spiel blockiert; Spieldaten werden separat erfasst.",bridge_unavailable:"DeckBild 0.3.77 oder neuer wird benötigt. Beide Plugins aktualisieren.",profile_prepare_failed:"FSR-Diagnoseprofil konnte nicht vorbereitet werden. DeckBild-Profil prüfen; keine fremden Grafikmodifikationen überschreiben.",launch_not_confirmed:"Steam-Startoptionen nicht bestätigt. Messung fortsetzen oder in DeckBild zurücksetzen.",measurement_busy:"Eine Messung oder ein noch nicht gesicherter Bericht ist vorhanden.",cleanup_pending:"Vorheriges Messprofil wird noch zurückgestellt.",outbox_full:"Lokale Warteschlange voll. Vor einer neuen Messung vorhandene Berichte übertragen.",invalid_saved_run:"Gespeicherter Messzustand ist beschädigt. Daten bleiben unverändert erhalten.",sync_failed:"Privater Versand fehlgeschlagen; Bericht bleibt lokal.",save_failed:"Bericht wird lokal aufbewahrt; Speicher oder Warteschlange prüfen."};
const startNativeAlphaProbe=callable("start_native_alpha_probe");
const stopNativeAlphaProbe=callable("stop_native_alpha_probe");
const nativeAlphaProbeStatus=callable("native_alpha_probe_status");
// Inserted into exact released LAB bundle; independent control and status.
// Inserted into exact released LAB bundle; independent control and status.
// Inserted into exact released LAB bundle; independent control and status.
// Inserted into exact released LAB bundle; independent control and status.
// Inserted into exact released LAB bundle; independent control and status.
// Inserted into exact released LAB bundle; independent control and status.
// Inserted into exact released LAB bundle; independent control and status.
function NativeAlphaProbePanel({fixedActive,mainBusy}) {
    const [probe,setProbe]=SP_REACT.useState(null), [busy,setBusy]=SP_REACT.useState(false), [error,setError]=SP_REACT.useState("");
    const locked=SP_REACT.useRef(false);
    SP_REACT.useEffect(()=>{
        let mounted=true,running=false;
        const refresh=async()=>{
            if(running)return;running=true;
            try {const v=await nativeAlphaProbeStatus();if(mounted)setProbe(v);}
            catch {if(mounted)setProbe(null);}
            finally {running=false;}
        };
        void refresh();
        const timer=setInterval(()=>void refresh(),2000);
        return()=>{mounted=false;clearInterval(timer);};
    },[]);
    const running=probe?.state==="running";
    const labels={idle:"Bereit",running:"Läuft",complete:"Messung beendet",failed:"Fehlgeschlagen",cancelled:"Abgebrochen"};
    const messages={close_games:"Spiel vollständig beenden.",measurement_running:"Andere Messung zuerst beenden.",already_running:"Messung läuft bereits.",package_missing:"Qualifiziertes Testpaket fehlt.",confirmation_required:"Bestätigung erforderlich.",save_failed:"Vorherigen Bericht zuerst dauerhaft speichern.",outbox_full:"Berichtswarteschlange voll."};
    const failures={nonroot_required:"Steam-Benutzer nicht verfügbar",idle_or_memory:"Spiel aktiv oder zu wenig freier Speicher",amd_pci_missing:"AMD-Grafikhardware nicht erkannt",payload_invalid:"Testpaket ungültig",proton_missing:"Unterstütztes Proton fehlt",graphics_session_missing:"Grafiksitzung nicht erkannt",control_timeout:"FSR-Kontrolltest: Zeitlimit",control_failed:"FSR-Kontrolltest fehlgeschlagen",control_invalid:"FSR-Kontrollnachweis ungültig",probe_timeout:"Modelltest: Zeitlimit",probe_failed:"Modelltest fehlgeschlagen",probe_invalid:"Modellnachweis ungültig",payload_download_failed:"Privates Testpaket konnte nicht sicher geladen werden",worker_failed:"Testdienst fehlgeschlagen",supervisor_failed:"Messdienst ohne gültigen Abschlussbericht",cancelled:"Messung abgebrochen",interrupted:"Messung durch Neustart unterbrochen"};
    const row=(child)=>SP_JSX.jsx(DFL.PanelSectionRow,{children:child});
    const metric=(label,value)=>row(SP_JSX.jsx(Metric,{label,value}));
    const info=(message)=>row(SP_JSX.jsx("div",{style:note,children:message}));
    const report=probe?.report;
    const variants=report?.variants;
    const comparison=report?.comparison;
    const specialized=report?.specialization;
    const profile=report?.stage_profile;
    const stageNames=["Historienkopie","Eingabeaufbereitung","Erste neuronale Schicht","Residualblock 1","Residualblock 2","RGB-Rekonstruktion","Komposition"];
    return SP_JSX.jsxs(DFL.PanelSection,{title:"V11 · Hardwarevergleich (Review)",children:[
        info("Automatisch über Messung starten bei geschlossenem Spiel. Privater Download ca. 147 MB. Aktuelle Spezialisierung gegen Pack-Stem und Residual-Tile; separate Detailmessung."),
        metric("Status",probe?(labels[probe.state]??"Unbekannt"):"Backend nicht verfügbar"),
        probe?.progress&&running&&info(probe.progress),
        !probe?.ready&&probe&&info("Private LAB-Verbindung fehlt."),
        report?.status==="passed"&&metric(variants?"Spezialisierung · Referenz":report.reference_overlay_sha256?"Fusion · Referenz":"Original · Referenz",report.model_ms.toFixed(3)+" ms"),
        report?.status==="passed"&&metric("Ziel ≤ 2 ms",report.within_2ms?"Erreicht":"Überschritten"),
        report?.status==="passed"&&metric("FSR-Reset identisch",report.last_reset_bit_exact?"Ja":"Nein"),
        ...(["pack_stem","tile","profile"].flatMap(key=>{
            const v=variants?.[key];if(!v)return [];
            const name={pack_stem:"Pack-Stem",tile:"Residual-Tile",profile:"Spezialisierung · Detailmessung"}[key];
            const status=v.status==="passed"?"Bildgleich":v.status==="output_mismatch"?"Abweichende Ausgabe":"Nicht abgeschlossen";
            return [metric(name,status),...(v.status!=="failed"?[metric(name+" · Laufzeit",v.candidate_model_ms.toFixed(3)+" ms"),metric(name+" · Bitgleiche Frames",v.exact_frames+" / 6")]:[]),
              ...(v.status==="passed"&&key!=="profile"?[metric(name+" · Zeitänderung",((v.candidate_model_ms/v.reference_model_ms-1)*100).toFixed(1)+" %")]:[]),
              ...(v.status==="passed"&&key==="profile"?stageNames.map((n,i)=>metric(n,(1000*v.timing.stage_ticks[i]/v.timing.frequency).toFixed(3)+" ms")):[]),
              ...(v.status==="failed"?[info(name+": "+v.failure_code)]:[]),
              ...(v.download_diagnostic?[metric(name+" · Download",v.download_diagnostic.stage+" · "+v.download_diagnostic.reason)]:[])];
        })),
        variants?.profile?.status==="passed"&&info("Instrumentierte aktuelle Spezialisierung; nicht mit uninstrumentierten Vergleichszeiten gleichsetzen."),
        specialized&&metric("Spezialisierung",specialized.status==="passed"?"Bildgleich":specialized.status==="output_mismatch"?"Abweichende Ausgabe":"Nicht abgeschlossen"),
        specialized&&specialized.status!=="failed"&&metric("Neue Modelllaufzeit",specialized.specialized_model_ms.toFixed(3)+" ms"),
        specialized?.status==="passed"&&metric("Zeitänderung (Einzelprobe)",((specialized.specialized_model_ms/specialized.reference_model_ms-1)*100).toFixed(1)+" %"),
        specialized&&specialized.status!=="failed"&&metric("Spezialisierung ≤ 2 ms",specialized.specialized_within_2ms?"Erreicht":"Überschritten"),
        specialized&&specialized.status!=="failed"&&metric("Bitgleiche Frames",String(specialized.exact_frames)+" / 6"),
        specialized?.status==="failed"&&info("Fusion erhalten; Spezialisierung nicht abgeschlossen: "+({comparison_interrupted:"Unterbrochen",overlay_download_failed:"Zusatzdownload",overlay_invalid:"Zusatzpaket ungültig",not_idle:"Gerät nicht im Leerlauf",baseline_invalid:"Referenzprüfung",control_failed:"Kontrolllauf",control_invalid:"Kontrollnachweis",probe_failed:"Modelllauf",probe_invalid:"Modellnachweis"})[specialized.failure_code]),
        specialized?.download_diagnostic&&metric("Zusatzdownload",specialized.download_diagnostic.stage+" · "+specialized.download_diagnostic.reason+(specialized.download_diagnostic.http_status?" · HTTP "+specialized.download_diagnostic.http_status:"")),
        profile&&metric("Fusion · Detailmessung",profile.status==="passed"?"Bildgleich":profile.status==="output_mismatch"?"Abweichende Ausgabe":"Nicht abgeschlossen"),
        profile?.status==="passed"&&metric("Instrumentierte Einzelprobe",profile.profile_model_ms.toFixed(3)+" ms"),
        ...(profile?.status==="passed"?stageNames.map((name,i)=>metric(name,(1000*profile.timing.stage_ticks[i]/profile.timing.frequency).toFixed(3)+" ms")):[]),
        profile?.status==="failed"&&info("Vergleich bleibt erhalten; Detailmessung nicht abgeschlossen: "+({comparison_interrupted:"Unterbrochen",overlay_download_failed:"Zusatzdownload",overlay_invalid:"Zusatzpaket ungültig",not_idle:"Gerät nicht im Leerlauf",baseline_invalid:"Referenzprüfung",control_failed:"Kontrolllauf",control_invalid:"Kontrollnachweis",probe_failed:"Modelllauf",probe_invalid:"Modellnachweis"})[profile.failure_code]),
        profile?.download_diagnostic&&metric("Profiling-Download",profile.download_diagnostic.stage+" · "+profile.download_diagnostic.reason+(profile.download_diagnostic.http_status?" · HTTP "+profile.download_diagnostic.http_status:"")),
        profile?.status==="passed"&&info("Zeitstempelabschnitte der instrumentierten Fusion; nicht die Laufzeit der Spezialisierung. Die Instrumentierung kann die Gesamtlaufzeit beeinflussen."),
        comparison&&metric("Vergleich",comparison.status==="passed"?"Bildgleich":comparison.status==="output_mismatch"?"Abweichende Ausgabe":"Nicht abgeschlossen"),
        comparison&&comparison.status!=="failed"&&metric("Optimierte Modelllaufzeit",comparison.fused_model_ms.toFixed(3)+" ms"),
        comparison?.status==="passed"&&metric("Zeitänderung (Einzelprobe)",((comparison.fused_model_ms/comparison.baseline_model_ms-1)*100).toFixed(1)+" %"),
        comparison&&comparison.status!=="failed"&&metric("Bitgleiche Frames",String(comparison.exact_frames)+" / 6"),
        comparison?.status==="failed"&&info("Referenz erhalten; Vergleich nicht abgeschlossen: "+({comparison_interrupted:"Unterbrochen",overlay_download_failed:"Zusatzdownload",overlay_invalid:"Zusatzpaket ungültig",not_idle:"Gerät nicht im Leerlauf",baseline_invalid:"Referenzprüfung",control_failed:"Kontrolllauf",control_invalid:"Kontrollnachweis",probe_failed:"Modelllauf",probe_invalid:"Modellnachweis"})[comparison.failure_code]),
        comparison?.download_diagnostic&&metric("Zusatzdownload",comparison.download_diagnostic.stage+" · "+comparison.download_diagnostic.reason+(comparison.download_diagnostic.http_status?" · HTTP "+comparison.download_diagnostic.http_status:"")),
        report?.status==="failed"&&info(failures[report.failure_code]??"Test nicht bestätigt."),
        report?.diagnostic&&metric("Proton",({ge_10_32:"GE-Proton 10-32",experimental:"Experimental",proton_10:"Proton 10"})[report.diagnostic.proton]??"Unbekannt"),
        report?.diagnostic&&metric("Abgeschlossene Frames",String(report.diagnostic.frames_seen)+" / 3"),
        report?.diagnostic&&metric("FSR-Kontext",report.diagnostic.backend_open?"Bestätigt":report.diagnostic.context_created?"Erstellt":"Nicht bestätigt"),
        report?.download_diagnostic&&metric("Downloadphase",report.download_diagnostic.stage),
        report?.supervisor_diagnostic&&metric("Testdienstphase",report.supervisor_diagnostic.phase),
        report?.supervisor_diagnostic&&metric("Testdienstfehler",report.supervisor_diagnostic.reason+(report.supervisor_diagnostic.exit_code!==null?" · Exit "+report.supervisor_diagnostic.exit_code:"")),
        report?.supervisor_diagnostic&&metric("Testdienst gestartet",report.supervisor_diagnostic.worker_entered?"Ja":"Nicht bestätigt"),
        report?.download_diagnostic&&metric("Downloadfehler",report.download_diagnostic.reason+(report.download_diagnostic.http_status?" · HTTP "+report.download_diagnostic.http_status:"")),
        metric("Bericht",({none:"Noch kein Bericht",pending:"Lokal gespeichert · Versand ausstehend",uploaded:"Privat übertragen · bestätigt",save_failed:"Speichern wird erneut versucht"})[probe?.delivery]??"–"),
        probe?.sync_error&&info("Privater Versand fehlgeschlagen; Bericht bleibt lokal."),
        info("Nur skalare Messwerte werden über die eingerichtete private Verbindung übertragen. Einzelprobe ist kein Nachweis dauerhafter Spielleistung.")
    ]});
}
function Content() {
    const [s,setS]=SP_REACT.useState(null), [busy,setBusy]=SP_REACT.useState(false), [error,setError]=SP_REACT.useState(""), [advanced,setAdvanced]=SP_REACT.useState(false);
    const locked=SP_REACT.useRef(false);
    SP_REACT.useEffect(()=>{
        let mounted=true,running=false;
        let nextCleanup=0;
        const refresh=async()=>{
            if(running)return;running=true;
            try{
                let x=await status();
                if(x?.fixed?.cleanup_pending&&!x.fixed.active&&!locked.current&&Date.now()>=nextCleanup){
                    locked.current=true;nextCleanup=Date.now()+5000;
                    try{
                        const r=await fixedCleanup();
                        if(r?.error==="profile_changed"||r?.error==="profile_recovery_required")nextCleanup=Date.now()+30000;
                    }catch{/* durable backend obligation retained, no automatic overwrite */}
                    finally{locked.current=false;}
                    x=await status();
                }
                if(mounted)setS(x);
            }catch{if(mounted)setError("Lab nicht erreichbar. Plugin aktualisieren oder neu öffnen.");}
            finally{running=false;}
        };
        void refresh();const timer=setInterval(()=>void refresh(),2000);
        return()=>{mounted=false;clearInterval(timer);};
    },[]);
    const f=s?.fixed;
    const action=async(fn)=>{
        if(locked.current)return;locked.current=true;setBusy(true);setError("");
        try{await fn();setS(await status());}
        catch(e){setError(fixedErrors[e?.message]??e?.message??"Messung fehlgeschlagen.");}
        finally{locked.current=false;setBusy(false);}
    };
    const primary=()=>void action(async()=>{
        if(f?.active){
            await cancelMeasurement();
            const after=await status();
            if(after?.fixed?.cleanup_pending){try{await fixedCleanup();}catch{/* deferred and shown in status */}}
            return;
        }
        if(f?.cleanup_pending){await fixedCleanup();return;}
        let result=await startMeasurement(null,true);
        if(result?.error)throw Error(result.error);
        if(result.live===true||result.no_options===true)return;
        try{
            const before=await fixedLaunchOptions();
            if(result.phase==="needs_options")result=await startMeasurement(before,true);
            if(result?.error)throw Error(result.error);
            if(result.live===true||result.no_options===true)return;
            const confirmed=await fixedWriteOptions(before,result.launch);
            const done=await confirmMeasurement(confirmed);
            if(done?.error)throw Error(done.error);
        }catch(e){
            // Preserve a terminal report and release/defer any owned temporary profile.
            try{await cancelMeasurement();}catch{}
            throw e;
        }
    });
    const row=(child)=>SP_JSX.jsx(DFL.PanelSectionRow,{children:child});
    const metric=(label,value)=>row(SP_JSX.jsx(Metric,{label,value}));
    const info=(message)=>row(SP_JSX.jsx("div",{style:note,children:message}));
    const btn=(label,fn,disabled=false)=>row(SP_JSX.jsx(DFL.ButtonItem,{layout:"below",disabled,onClick:fn,children:label}));
    const phase=f?.phase??"idle";
    const states={pending:"Ausstehend",running:"Läuft",passed:"Bestanden",partial:"Teilweise",failed:"Fehlgeschlagen",blocked:"Blockiert",cancelled:"Abgebrochen"};
    return SP_JSX.jsxs(SP_JSX.Fragment,{children:[
      SP_JSX.jsxs(DFL.PanelSection,{title:"Einheitliche Messung · v1",children:[
        info("Vor oder während Witcher 3 starten. Dein gewähltes Upscaling (auch Spielstandard) bleibt erhalten. Beim Stoppen werden die verfügbaren Daten automatisch privat übertragen. Isolierte Hardwaretests laufen nur bei geschlossenem Spiel."),
        btn(busy?"Messung wird verarbeitet …":f?.active?"Messung stoppen":"Messung starten",primary,busy||!f||phase==="save_failed"||!!f?.cleanup_pending&&!f?.active),
        metric("Status",fixedLabels[phase]??phase),
        f?.selection&&metric("Upscaler",({stock:"Spielstandard",fsr3:"FSR 3.1",fsr4:"FSR 4",fsr2:"FSR 2",unknown:"Unbekannt"})[f.selection.scale]??f.selection.scale),
        f?.selection?.scale==="stock"&&info("Spieleigenes Upscaling bleibt unverändert. Ohne kompatible native Schnittstelle sind interne FSR-Renderdaten nicht verfügbar; Performance wird trotzdem gemessen."),
        f?.stages?.gameplay?.reason==="observer_not_loaded"&&info("Interne Renderdaten nicht verfügbar. Vorhandene Performance-Daten bleiben im Bericht."),
        f?.cleanup_pending&&!f?.active&&info(f.cleanup_error==="profile_changed"||f.cleanup_error==="profile_recovery_required"
            ?"Rückstellung blockiert: Grafikprofil oder Startoptionen wurden geändert. Keine fremden Einstellungen überschrieben."
            :f.cleanup_error==="game_running"?"Messung gespeichert. Profilrückstellung nach Spielende."
            :"Temporäres Messprofil wird zurückgestellt, sobald das Spiel geschlossen ist."),
        f?.progress&&info(f.progress),
        phase==="waiting_game"&&info("Hardware- und FSR-Phasen sind beendet. Starte jetzt Witcher 3 in DX12. Die Datenerfassung läuft automatisch."),
        (phase==="gameplay"||phase==="close_game")&&metric("Spielzeit",String(f?.elapsed_s??0)+" / mindestens 120 s"),
        phase==="close_game"&&info("Du kannst jetzt Messung stoppen oder das Spiel beenden. Lab sammelt die verfügbaren Daten automatisch."),
        
        error&&info(error),
        f?.error&&info(fixedErrors[f.error]??"Bericht oder Messung konnte nicht vollständig verarbeitet werden.")
      ]}),
      SP_JSX.jsxs(DFL.PanelSection,{title:"Messprotokoll",children:[
        ...[["environment","Umgebung und Hardware"],["hardware","Fester Hardwaretest"],["fsr","Fester FSR-Test"],["gameplay","Spieldiagnose und Performance"]].map(([key,label])=>metric(label,states[f?.stages?.[key]?.status]??"Ausstehend")),
        ...[["depth","Tiefendaten"],["motion","Bewegungsdaten"]].map(([key,label])=>metric(label,({producer_reported_statistics:"Adapter-Messstatistik",dispatch_metadata:"FSR-Puffer-Metadaten",candidate_only:"Nur Puffer-Kandidat",unavailable:"Nicht verfügbar"})[f?.render_inputs?.[key]]??"Noch nicht ausgewertet")),
        metric("Bericht",f?.delivery==="uploaded"?"Privat übertragen · bestätigt":f?.delivery==="pending"?"Lokal gespeichert · Übertragung ausstehend":"Noch kein Bericht"),
        metric("Offen / bestätigt",String(f?.pending??"–")+" / "+String(f?.uploaded??"–")),
        info("Jede Messung verwendet dieselben vier Messbereiche. Fehlende Daten bleiben im Bericht gekennzeichnet. Automatische private Übertragung, keine Zwischenablage.")
      ]}),
      SP_JSX.jsx(NativeAlphaProbePanel,{fixedActive:!!f?.active||!!f?.cleanup_pending,mainBusy:busy}),
      SP_JSX.jsxs(DFL.PanelSection,{title:"Verbindung",children:[
        metric("Private Lab-Verbindung",f?.connected?"Eingerichtet":"Nicht verbunden"),
        btn(advanced?"Verbindung ausblenden":"Verbindung verwalten",()=>setAdvanced(!advanced),busy),
        advanced&&SP_JSX.jsxs(SP_JSX.Fragment,{children:[
            btn("Übertragung erneut versuchen",()=>void action(syncNow),busy||!f?.connected),
            !f?.connected&&btn("GitHub-Verbindung herstellen",()=>void action(startDevice),busy),
            s?.device_login?.state==="waiting"&&SP_JSX.jsxs(SP_JSX.Fragment,{children:[
                info("GitHub-Geräteanmeldung auf dem Handy öffnen, Code eingeben und bestätigen."),
                row(SP_JSX.jsx(DeviceQR,{})),metric("Code",s.device_login.user_code??"–"),
                btn("Anmeldung abbrechen",()=>void action(cancelDevice),busy)
            ]}),
            s?.upload==="private_github"&&btn("Private Verbindung trennen",()=>void action(disableUpload),busy),
            info("Das Abmelden löscht keine lokal gespeicherten Berichte. Bei fehlender Verbindung werden sie später übertragen.")
        ]})
      ]})
    ]});
}

var index = definePlugin(() => ({ name: "DeckBild Lab", titleView: SP_JSX.jsx("div", { className: DFL.staticClasses.Title, children: "DeckBild Lab" }), content: SP_JSX.jsx(Content, {}), icon: SP_JSX.jsx(FaFlask, {}) }));

export { index as default };
//# sourceMappingURL=index.js.map
