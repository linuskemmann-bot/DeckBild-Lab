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
