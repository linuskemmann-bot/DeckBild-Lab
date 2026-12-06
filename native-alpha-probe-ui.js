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
    const act=async()=>{
        if(locked.current)return;locked.current=true;setBusy(true);setError("");
        try {
            if(running)await stopNativeAlphaProbe();
            else {
                const r=await startNativeAlphaProbe(true);
                if(r!=="started")throw Error(messages[r]??"Start nicht möglich.");
            }
            setProbe(await nativeAlphaProbeStatus());
        } catch(e){setError(e?.message??"Hardwaretest fehlgeschlagen.");}
        finally{locked.current=false;setBusy(false);}
    };
    const row=(child)=>SP_JSX.jsx(DFL.PanelSectionRow,{children:child});
    const metric=(label,value)=>row(SP_JSX.jsx(Metric,{label,value}));
    const info=(message)=>row(SP_JSX.jsx("div",{style:note,children:message}));
    const report=probe?.report;
    return SP_JSX.jsxs(DFL.PanelSection,{title:"V11 · Hardware-Einzelprobe (Review)",children:[
        info("Spiel schließen. Das Testpaket wird bei Start einmalig privat geladen (ca. 120 MB). Keine Spieländerungen."),
        row(SP_JSX.jsx(DFL.ButtonItem,{layout:"below",disabled:busy||(!running&&(mainBusy||fixedActive||!probe?.ready)),onClick:()=>void act(),children:running?"Einzelprobe stoppen":"V11-Hardwareprobe starten"})),
        metric("Status",probe?(labels[probe.state]??"Unbekannt"):"Backend nicht verfügbar"),
        probe?.progress&&running&&info(probe.progress),
        !probe?.ready&&probe&&info("Private LAB-Verbindung fehlt."),
        report?.status==="passed"&&metric("Modelllaufzeit",report.model_ms.toFixed(3)+" ms"),
        report?.status==="passed"&&metric("Ziel ≤ 2 ms",report.within_2ms?"Erreicht":"Überschritten"),
        report?.status==="passed"&&metric("FSR-Reset identisch",report.last_reset_bit_exact?"Ja":"Nein"),
        report?.status==="failed"&&info(failures[report.failure_code]??"Test nicht bestätigt."),
        report?.diagnostic&&metric("Proton",({ge_10_32:"GE-Proton 10-32",experimental:"Experimental",proton_10:"Proton 10"})[report.diagnostic.proton]??"Unbekannt"),
        report?.diagnostic&&metric("Abgeschlossene Frames",String(report.diagnostic.frames_seen)+" / 3"),
        report?.diagnostic&&metric("FSR-Kontext",report.diagnostic.backend_open?"Bestätigt":report.diagnostic.context_created?"Erstellt":"Nicht bestätigt"),
        error&&info(error),
        metric("Bericht",({none:"Noch kein Bericht",pending:"Lokal gespeichert · Versand ausstehend",uploaded:"Privat übertragen · bestätigt",save_failed:"Speichern wird erneut versucht"})[probe?.delivery]??"–"),
        probe?.sync_error&&info("Privater Versand fehlgeschlagen; Bericht bleibt lokal."),
        info("Nur skalare Messwerte werden über die eingerichtete private Verbindung übertragen. Einzelprobe ist kein Nachweis dauerhafter Spielleistung.")
    ]});
}
