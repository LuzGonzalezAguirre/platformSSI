import {useEffect,useState} from "react";
import {useTranslation} from "react-i18next";
import {Settings2, FolderLock, CheckCircle2, AlertCircle, Save, RefreshCw} from "lucide-react";
import {toolingApi} from "./api";
import type {SettingsInput,ToolingSettings,StorageCheck} from "./api";
import "./tooling.css";
import NamingAreaSettings from "./NamingAreaSettings";

type NamingField="code_template"|"revision_template";
function TemplateEditor({value,field,change,disabled}:{value:string;field:NamingField;change:(v:string)=>void;disabled:boolean}){
  const {t}=useTranslation();const l=(k:string)=>t("tooling.settings."+k);
  const variable=field==="code_template"?"sequence":"revision";
  const match=value.match(new RegExp("^(.*)\\{"+variable+"(?::(0[1-9][0-9]?d|d))?\\}(.*)$"));
  const [advanced,setAdvanced]=useState(false);
  const prefix=match?.[1]||"",suffix=match?.[3]||"",digits=match?.[2]?.startsWith("0")?match[2].slice(1,-1):"1";
  function compose(p:string,d:string,s:string){change(p+"{"+variable+(d==="1"?"":":0"+d+"d")+"}"+s);}
  return <section className="tl-template-editor"><div className="tl-row"><strong>{l(field)}</strong><label className="tl-inline-check"><input type="checkbox" checked={advanced||!match} disabled={!match||disabled} onChange={e=>setAdvanced(e.target.checked)}/>{l("advanced")}</label></div>
  {advanced||!match?<label>{l("template")}<input maxLength={field==="code_template"?200:100} value={value} disabled={disabled} onChange={e=>change(e.target.value)}/></label>:<div className="tl-template-grid"><label>{l("prefix")}<input value={prefix} disabled={disabled} onChange={e=>compose(e.target.value,digits,suffix)}/></label><label>{l("digits")}<select value={digits} disabled={disabled} onChange={e=>compose(prefix,e.target.value,suffix)}>{Array.from({length:99},(_,i)=>i+1).map(n=><option key={n} value={n}>{n}</option>)}</select></label><label>{l("suffix")}<input value={suffix} disabled={disabled} onChange={e=>compose(prefix,digits,e.target.value)}/></label></div>}
  <small className="tl-template-code">{value}</small></section>;
}

export default function ToolingSettingsPage(){
  const {t}=useTranslation();const l=(k:string)=>t("tooling.settings."+k);
  const [saved,setSaved]=useState<ToolingSettings|null>(null);const [draft,setDraft]=useState<SettingsInput|null>(null);const [error,setError]=useState("");const [notice,setNotice]=useState("");const [busy,setBusy]=useState(false);const [retry,setRetry]=useState(0);
  const [preview,setPreview]=useState<{full_name:string;next_sequence:string}|null>(null);const [previewError,setPreviewError]=useState(false);const [previewBusy,setPreviewBusy]=useState(false);
  const [diagnostics,setDiagnostics]=useState<{design:StorageCheck;images:StorageCheck}|null>(null);const [testing,setTesting]=useState(false);
  useEffect(()=>{let live=true;setError("");toolingApi.settings().then(r=>{if(live){setSaved(r);setDraft({code_template:r.code_template,revision_template:r.revision_template,design_root:r.design_root,image_root:r.image_root});}}).catch(()=>{if(live)setError(l("loadError"));});return()=>{live=false;};},[retry]);
  const [networkBusy,setNetworkBusy]=useState(false);
  async function loadNetworkPaths(){if(busy||testing||networkBusy)return;setNetworkBusy(true);setError("");setNotice("");setDiagnostics(null);try{const r=await toolingApi.networkTest();setDraft(old=>old?{...old,design_root:r.design.path,image_root:r.images.path}:old);setDiagnostics({design:r.design,images:r.images});}catch{setError(l("networkError"));}finally{setNetworkBusy(false);}}
  const code=draft?.code_template,rev=draft?.revision_template;
  useEffect(()=>{if(code===undefined||rev===undefined)return;let live=true;setPreview(null);setPreviewError(false);setPreviewBusy(true);const timer=window.setTimeout(()=>{toolingApi.settingsPreview({code_template:code,revision_template:rev}).then(r=>{if(live)setPreview(r);}).catch(()=>{if(live)setPreviewError(true);}).finally(()=>{if(live)setPreviewBusy(false);});},250);return()=>{live=false;window.clearTimeout(timer);};},[code,rev,retry]);
  function change(key:keyof SettingsInput,value:string){setDraft(old=>old?{...old,[key]:value}:null);setNotice("");setError("");if(key==="design_root"||key==="image_root")setDiagnostics(null);else{setPreview(null);setPreviewBusy(true);}}
  const dirty=!!draft&&!!saved&&Object.keys(draft).some(k=>draft[k as keyof SettingsInput]!==saved[k as keyof SettingsInput]);
  async function save(e:React.FormEvent){e.preventDefault();if(!draft||!preview||busy||testing||networkBusy)return;setBusy(true);setError("");setNotice("");try{const r=await toolingApi.saveSettings(draft);setSaved(r);setDraft({code_template:r.code_template,revision_template:r.revision_template,design_root:r.design_root,image_root:r.image_root});setNotice(l("saved"));setRetry(n=>n+1);}catch{setError(l("saveError"));}finally{setBusy(false);}}
  async function test(){if(!draft||testing||busy||networkBusy)return;setTesting(true);setDiagnostics(null);setError("");try{setDiagnostics(await toolingApi.storageTest({design_root:draft.design_root,image_root:draft.image_root}));}catch{setError(l("testError"));}finally{setTesting(false);}}
  return <div className="tl-page tl-settings"><header className="tl-row"><div><h1><Settings2 size={21}/> {l("title")}</h1><p>{l("subtitle")}</p></div></header>
  {error&&<p className="tl-error" role="alert">{error} {!draft&&<button onClick={()=>setRetry(n=>n+1)}>{t("tooling.retry")}</button>}</p>}{notice&&<p className="tl-notice" role="status">{notice}</p>}
  {!draft&&!error&&<p>{t("tooling.loading")}</p>}{draft&&<form onSubmit={save} className="tl-form"><section className="tl-card tl-form"><h3>{t("tooling.namingAreas.globalSettings")}</h3><small>{l("namingHint")}</small><div className="tl-settings-grid"><TemplateEditor field="code_template" value={draft.code_template} disabled={busy} change={v=>change("code_template",v)}/><TemplateEditor field="revision_template" value={draft.revision_template} disabled={busy} change={v=>change("revision_template",v)}/></div>
  <div className="tl-settings-preview"><div><small>{l("preview")}</small><strong>{previewBusy?t("tooling.loading"):preview?.full_name||"—"}</strong>{previewError&&<small className="tl-error">{l("invalidTemplate")}</small>}</div><div><small>{l("nextSequence")}</small><strong>{preview?.next_sequence||saved?.next_sequence||"—"}</strong></div></div><small>{l("previewHint")}</small></section>
  <section className="tl-card tl-form"><div className="tl-row"><h3>{l("storage")}</h3><button type="button" disabled={busy||testing||networkBusy} onClick={loadNetworkPaths}><FolderLock size={15}/>{networkBusy?t("tooling.loading"):l("useNetworkPaths")}</button></div><small>{l("storageHint")}</small><label>{l("designRoot")}<input maxLength={500} value={draft.design_root} disabled={busy||testing||networkBusy} onChange={e=>change("design_root",e.target.value)}/></label><label>{l("imageRoot")}<input maxLength={500} value={draft.image_root} disabled={busy||testing||networkBusy} onChange={e=>change("image_root",e.target.value)}/></label>
  <div className="tl-row"><h3>{l("diagnostics")}</h3><button type="button" disabled={testing||busy||networkBusy} onClick={test}><RefreshCw size={15}/>{testing?t("tooling.loading"):l("test")}</button></div><div className="tl-settings-grid">{(["design","images"] as const).map(k=>{const result=diagnostics?.[k];return <div className="tl-storage-result" key={k}><div className="tl-row"><strong>{l(k==="design"?"designRoot":"imageRoot")}</strong>{result&&(result.status==="ok"?<CheckCircle2 size={17} color="#16a34a"/>:<AlertCircle size={17} color="var(--color-stopped)"/>)}</div><small>{result?l("status_"+result.status):l("notTested")}</small>{result&&<small>{l("read")}: {t("tooling."+(result.readable?"yes":"no"))} · {l("write")}: {t("tooling."+(result.writable?"yes":"no"))}</small>}</div>;})}</div><small>{l("historicalHint")}</small></section>
  <div className="tl-row tl-end"><button type="button" disabled={!dirty||busy||testing||networkBusy} onClick={()=>{if(saved){setDraft({code_template:saved.code_template,revision_template:saved.revision_template,design_root:saved.design_root,image_root:saved.image_root});setDiagnostics(null);setError("");setNotice("");}}}>{l("discard")}</button><button className="tl-primary" disabled={!dirty||!preview||previewBusy||busy||testing||networkBusy}><Save size={15}/>{busy?t("tooling.loading"):l("save")}</button></div></form>}<NamingAreaSettings/></div>;
}
