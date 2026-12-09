import {useEffect,useState} from "react";
import {useTranslation} from "react-i18next";
import {toolingApi} from "./api";
import type {ToolingArea,AreaInput,NamingConfig,BU} from "./api";

const blank:AreaInput={qwall_bu_id:null,prefix:"",is_active:true};
export default function NamingAreaSettings(){
  const {t}=useTranslation();const l=(k:string)=>t("tooling.namingAreas."+k);
  const [areas,setAreas]=useState<ToolingArea[]>([]),[config,setConfig]=useState<NamingConfig|null>(null);
  const [source,setSource]=useState<BU[]>([]),[sourceError,setSourceError]=useState(false);
  const [area,setArea]=useState<AreaInput>(blank),[editing,setEditing]=useState<number|undefined>();
  const [selected,setSelected]=useState(""),[busy,setBusy]=useState(false),[error,setError]=useState(""),[notice,setNotice]=useState("");
  const [preview,setPreview]=useState<{code:string;child:string;full_name:string;next_sequence:string}|null>(null);
  const [previewError,setPreviewError]=useState(false);
  async function load(){try{const [a,c]=await Promise.all([toolingApi.adminAreas(),toolingApi.namingConfig()]);setAreas(a);setConfig(c);}catch{setError(l("error"));}}
  async function loadSource(){setSourceError(false);try{setSource(await toolingApi.areaSource());}catch{setSourceError(true);}}
  useEffect(()=>{void load();void loadSource();},[]);
  useEffect(()=>{if(!config)return;let live=true;setPreview(null);setPreviewError(false);
    if(config.naming_mode!=="global"&&!selected)return;
    const timer=window.setTimeout(()=>{toolingApi.namingPreview(config,config.naming_mode==="global"?null:Number(selected)).then(r=>{if(live)setPreview(r);}).catch(()=>{if(live)setPreviewError(true);});},250);
    return()=>{live=false;window.clearTimeout(timer);};
  },[config,selected,areas]);
  async function saveArea(e:React.FormEvent){e.preventDefault();setBusy(true);setError("");setNotice("");try{await toolingApi.saveArea(area,editing);setAreas(await toolingApi.adminAreas());setSelected("");setEditing(undefined);setArea(blank);setNotice(l("saved"));}catch{setError(l("error"));}finally{setBusy(false);}}
  async function saveNaming(e:React.FormEvent){e.preventDefault();if(!config)return;setBusy(true);setError("");setNotice("");try{setConfig(await toolingApi.saveNaming(config));setNotice(l("saved"));}catch{setError(l("error"));}finally{setBusy(false);}}
  return <div className="tl-form">
    {error&&<p className="tl-error" role="alert">{error}</p>}{notice&&<p className="tl-notice" role="status">{notice}</p>}
    <section className="tl-card tl-form"><h3>{l("catalog")}</h3><small>{l("hint")}</small>{sourceError&&<p className="tl-error">{l("error")} <button type="button" onClick={loadSource}>{t("tooling.retry")}</button></p>}
      {areas.map(a=><div className="tl-row tl-wrap" key={a.id}><strong>{a.name} · {a.prefix}</strong><small>{l(a.is_active?"active":"inactive")} · {l("last")}: {a.last_value}</small><button type="button" disabled={busy} onClick={()=>{setEditing(a.id);setArea({qwall_bu_id:a.qwall_bu_id,prefix:a.prefix,is_active:a.is_active});}}>{l("edit")}</button></div>)}
      <form className="tl-form" onSubmit={saveArea}><div className="tl-settings-grid"><label>{l("area")} · Q-Wall<select required disabled={busy||!!(areas.find(a=>a.id===editing)?.qwall_bu_id)} value={area.qwall_bu_id??""} onChange={e=>setArea({...area,qwall_bu_id:e.target.value?Number(e.target.value):null})}><option value="">—</option>{source.filter(u=>!areas.some(a=>a.qwall_bu_id===u.bu_id&&a.id!==editing)).map(u=><option key={u.bu_id} value={u.bu_id}>{u.bu_name}</option>)}{area.qwall_bu_id&&!source.some(u=>u.bu_id===area.qwall_bu_id)&&<option value={area.qwall_bu_id}>{areas.find(a=>a.id===editing)?.name}</option>}</select></label><label>{l("prefix")}<input required maxLength={40} value={area.prefix} onChange={e=>setArea({...area,prefix:e.target.value})}/></label></div><label className="tl-inline-check"><input type="checkbox" checked={area.is_active} onChange={e=>setArea({...area,is_active:e.target.checked})}/>{l("active")}</label><div className="tl-row tl-end"><button type="button" onClick={()=>{setArea(blank);setEditing(undefined);}}>{l("clear")}</button><button className="tl-primary" disabled={busy||!area.qwall_bu_id}>{l(editing===undefined?"add":"save")}</button></div></form>
    </section>
    {config&&<form className="tl-card tl-form" onSubmit={saveNaming}><h3>{l("configuration")}</h3><label>{l("mode")}<select value={config.naming_mode} onChange={e=>setConfig({...config,naming_mode:e.target.value as NamingConfig["naming_mode"]})}>{(["global","area","combined"] as const).map(m=><option key={m} value={m}>{l(m)}</option>)}</select></label>
    <div className="tl-settings-grid"><label>{l("areaTemplate")}<input maxLength={200} required value={config.area_template} onChange={e=>setConfig({...config,area_template:e.target.value})}/></label><label>{l("combinedTemplate")}<input maxLength={200} required value={config.combined_template} onChange={e=>setConfig({...config,combined_template:e.target.value})}/></label></div>
    <label>{l("childDigits")}<select value={config.child_digits} onChange={e=>setConfig({...config,child_digits:Number(e.target.value)})}>{Array.from({length:9},(_,i)=><option key={i+1}>{i+1}</option>)}</select></label>
    {config.naming_mode!=="global"&&<label>{l("area")}<select value={selected} onChange={e=>setSelected(e.target.value)}><option value="">—</option>{areas.filter(a=>a.is_active).map(a=><option key={a.id} value={a.id}>{a.name} · {a.prefix}</option>)}</select></label>}
    <div className="tl-preview"><small>{l("preview")}</small><strong>{preview?.full_name||"—"}</strong><small>{l("child")}: {preview?.child||"—"}</small><small>{l("next")}: {preview?.next_sequence||"—"}</small>{previewError&&<small className="tl-error">{l("error")}</small>}</div>
    <div className="tl-row tl-end"><button className="tl-primary" disabled={busy||!preview}>{l("save")}</button></div></form>}
  </div>;
}
