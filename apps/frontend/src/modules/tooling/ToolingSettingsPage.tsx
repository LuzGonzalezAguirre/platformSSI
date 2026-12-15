import {useEffect,useState} from "react";
import {useTranslation} from "react-i18next";
import {Settings2, FolderLock, CheckCircle2, AlertCircle, Save, RefreshCw} from "lucide-react";
import {toolingApi} from "./api";
import type {SettingsInput,ToolingSettings,StorageCheck} from "./api";
import "./tooling.css";
import NamingAreaSettings from "./NamingAreaSettings";

export default function ToolingSettingsPage(){
  const {t}=useTranslation();const l=(k:string)=>t("tooling.settings."+k);
  const [saved,setSaved]=useState<ToolingSettings|null>(null);const [draft,setDraft]=useState<SettingsInput|null>(null);const [error,setError]=useState("");const [notice,setNotice]=useState("");const [busy,setBusy]=useState(false);const [retry,setRetry]=useState(0);
  const [diagnostics,setDiagnostics]=useState<{design:StorageCheck;images:StorageCheck}|null>(null);const [testing,setTesting]=useState(false);
  const [networkBusy,setNetworkBusy]=useState(false);
  useEffect(()=>{
    let live=true;
    setError("");
    setNetworkBusy(false);
    async function load(){
      try{
        const r=await toolingApi.settings();
        if(!live)return;
        setSaved(r);
        const initial={code_template:r.code_template,revision_template:r.revision_template,design_root:r.design_root,image_root:r.image_root};
        setDraft(initial);
        // Prefer the proxy network roots on entry, even if local roots were saved.
        // Persist only after the administrator explicitly saves.
        setNetworkBusy(true);
        try{
          const network=await toolingApi.networkTest();
          if(!live)return;
          setDraft(current=>current?{
            ...current,
            design_root:network.design.configured&&network.design.path?network.design.path:current.design_root,
            image_root:network.images.configured&&network.images.path?network.images.path:current.image_root,
          }:current);
          // Do not display diagnostics for a different, previously saved root.
          setDiagnostics(network.design.configured&&network.design.path&&network.images.configured&&network.images.path?{design:network.design,images:network.images}:null);
        }catch{if(live)setError(l("networkError"));}
        finally{if(live)setNetworkBusy(false);}
      }catch{if(live)setError(l("loadError"));}
    }
    void load();
    return()=>{live=false;};
  },[retry]);
  async function loadNetworkPaths(){if(busy||testing||networkBusy)return;setNetworkBusy(true);setError("");setNotice("");setDiagnostics(null);try{const r=await toolingApi.networkTest();setDraft(old=>old?{...old,design_root:r.design.path,image_root:r.images.path}:old);setDiagnostics({design:r.design,images:r.images});}catch{setError(l("networkError"));}finally{setNetworkBusy(false);}}
  function change(key:keyof SettingsInput,value:string){setDraft(old=>old?{...old,[key]:value}:null);setNotice("");setError("");if(key==="design_root"||key==="image_root")setDiagnostics(null);}
  const dirty=!!draft&&!!saved&&Object.keys(draft).some(k=>draft[k as keyof SettingsInput]!==saved[k as keyof SettingsInput]);
  async function save(e:React.FormEvent){e.preventDefault();if(!draft||busy||testing||networkBusy)return;setBusy(true);setError("");setNotice("");try{const r=await toolingApi.saveSettings({design_root:draft.design_root,image_root:draft.image_root});setSaved(r);setDraft({code_template:r.code_template,revision_template:r.revision_template,design_root:r.design_root,image_root:r.image_root});setNotice(l("saved"));}catch{setError(l("saveError"));}finally{setBusy(false);}}
  async function test(){if(!draft||testing||busy||networkBusy)return;setTesting(true);setDiagnostics(null);setError("");try{setDiagnostics(await toolingApi.storageTest({design_root:draft.design_root,image_root:draft.image_root}));}catch{setError(l("testError"));}finally{setTesting(false);}}
  return <div className="tl-page tl-settings"><header className="tl-row"><div><h1><Settings2 size={21}/> {l("title")}</h1><p>{l("subtitle")}</p></div></header>
  {error&&<p className="tl-error" role="alert">{error} {!draft&&<button onClick={()=>setRetry(n=>n+1)}>{t("tooling.retry")}</button>}</p>}{notice&&<p className="tl-notice" role="status">{notice}</p>}
  <NamingAreaSettings/>
  {!draft&&!error&&<p>{t("tooling.loading")}</p>}{draft&&<form onSubmit={save} className="tl-form"><section className="tl-card tl-form"><div className="tl-row"><h3>{l("storage")}</h3><button type="button" disabled={busy||testing||networkBusy} onClick={loadNetworkPaths}><FolderLock size={15}/>{networkBusy?t("tooling.loading"):l("useNetworkPaths")}</button></div><small>{l("storageHint")}</small><label>{l("designRoot")}<input maxLength={500} value={draft.design_root} disabled={busy||testing||networkBusy} onChange={e=>change("design_root",e.target.value)}/></label><label>{l("imageRoot")}<input maxLength={500} value={draft.image_root} disabled={busy||testing||networkBusy} onChange={e=>change("image_root",e.target.value)}/></label>
  <div className="tl-row"><h3>{l("diagnostics")}</h3><button type="button" disabled={testing||busy||networkBusy} onClick={test}><RefreshCw size={15}/>{testing?t("tooling.loading"):l("test")}</button></div><div className="tl-settings-grid">{(["design","images"] as const).map(k=>{const result=diagnostics?.[k];return <div className="tl-storage-result" key={k}><div className="tl-row"><strong>{l(k==="design"?"designRoot":"imageRoot")}</strong>{result&&(result.status==="ok"?<CheckCircle2 size={17} color="#16a34a"/>:<AlertCircle size={17} color="var(--color-stopped)"/>)}</div><small>{result?l("status_"+result.status):l("notTested")}</small>{result&&<small>{l("read")}: {t("tooling."+(result.readable?"yes":"no"))} · {l("write")}: {t("tooling."+(result.writable?"yes":"no"))}</small>}</div>;})}</div><small>{l("historicalHint")}</small></section>
  <div className="tl-row tl-end"><button type="button" disabled={!dirty||busy||testing||networkBusy} onClick={()=>{if(saved){setDraft({code_template:saved.code_template,revision_template:saved.revision_template,design_root:saved.design_root,image_root:saved.image_root});setDiagnostics(null);setError("");setNotice("");}}}>{l("discard")}</button><button className="tl-primary" disabled={!dirty||busy||testing||networkBusy}><Save size={15}/>{busy?t("tooling.loading"):l("save")}</button></div></form>}</div>;
}
