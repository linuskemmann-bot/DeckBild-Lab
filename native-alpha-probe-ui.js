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
