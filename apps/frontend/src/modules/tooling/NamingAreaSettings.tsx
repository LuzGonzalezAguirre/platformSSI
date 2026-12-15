import {useEffect,useState} from "react";
import {useTranslation} from "react-i18next";
import {toolingApi} from "./api";
import type {ToolingArea,AreaInput,NamingConfig,BU} from "./api";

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

function AreaTemplateEditor({value,change,disabled,title}:{value:string;change:(v:string)=>void;disabled:boolean;title:string}){
  const {t}=useTranslation();const l=(k:string)=>t("tooling.settings."+k);
  const match=value.match(/^(.*?)\{area\}(.*?)\{sequence(?::(0[1-9][0-9]?d|d))?\}(.*?)$/);
  const simple=!!match&&!/[{}]/.test((match?.[1]||"")+(match?.[2]||"")+(match?.[4]||""));
  const [advanced,setAdvanced]=useState(false);
  const digits=match?.[3]?.startsWith("0")?match[3].slice(1,-1):"1";
  function compose(prefix:string,separator:string,width:string,suffix:string){change(prefix+"{area}"+separator+"{sequence"+(width==="1"?"":":0"+width+"d")+"}"+suffix);}
  return <section className="tl-template-editor"><div className="tl-row"><strong>{title}</strong><label className="tl-inline-check"><input type="checkbox" checked={advanced||!simple} disabled={disabled||!simple} onChange={e=>setAdvanced(e.target.checked)}/>{l("advanced")}</label></div>
  {advanced||!simple?<label>{l("template")}<input maxLength={200} value={value} disabled={disabled} onChange={e=>change(e.target.value)}/></label>:<div className="tl-area-template-grid"><label>{l("prefix")}<input value={match?.[1]||""} disabled={disabled} onChange={e=>compose(e.target.value,match?.[2]||"",digits,match?.[4]||"")}/></label><label>{t("tooling.namingAreas.separator")}<input value={match?.[2]||""} disabled={disabled} onChange={e=>compose(match?.[1]||"",e.target.value,digits,match?.[4]||"")}/></label><label>{l("digits")}<select value={digits} disabled={disabled} onChange={e=>compose(match?.[1]||"",match?.[2]||"",e.target.value,match?.[4]||"")}>{Array.from({length:99},(_,i)=>i+1).map(v=><option key={v} value={v}>{v}</option>)}</select></label><label>{l("suffix")}<input value={match?.[4]||""} disabled={disabled} onChange={e=>compose(match?.[1]||"",match?.[2]||"",digits,e.target.value)}/></label></div>}
  <small className="tl-template-code">{value}</small></section>;
}

const blank:AreaInput={qwall_bu_id:null,prefix:"",is_active:true};
export default function NamingAreaSettings(){
  const {t}=useTranslation();const l=(k:string)=>t("tooling.namingAreas."+k);
  const [areas,setAreas]=useState<ToolingArea[]>([]),[config,setConfig]=useState<NamingConfig|null>(null);
  const [source,setSource]=useState<BU[]>([]),[sourceError,setSourceError]=useState(false);
  const [area,setArea]=useState<AreaInput>(blank),[editing,setEditing]=useState<number|undefined>();
  const [selected,setSelected]=useState(""),[busy,setBusy]=useState(false),[error,setError]=useState(""),[notice,setNotice]=useState("");
  const [preview,setPreview]=useState<{code:string;child:string;nested:string;full_name:string;next_sequence:string}|null>(null);
  const [previewError,setPreviewError]=useState(false);const [previewBusy,setPreviewBusy]=useState(false);const [saved,setSaved]=useState<NamingConfig|null>(null);
  async function load(){try{const [a,c]=await Promise.all([toolingApi.adminAreas(),toolingApi.namingConfig()]);setAreas(a);setConfig(c);setSaved(c);}catch{setError(l("error"));}}
  async function loadSource(){setSourceError(false);try{setSource(await toolingApi.areaSource());}catch{setSourceError(true);}}
  useEffect(()=>{void load();void loadSource();},[]);
  useEffect(()=>{if(!config)return;let live=true;setPreview(null);setPreviewError(false);setPreviewBusy(false);
    if(config.naming_mode!=="global"&&!selected)return;
    setPreviewBusy(true);const timer=window.setTimeout(()=>{toolingApi.namingPreview(config,config.naming_mode==="global"?null:Number(selected)).then(r=>{if(live)setPreview(r);}).catch(()=>{if(live)setPreviewError(true);}).finally(()=>{if(live)setPreviewBusy(false);});},250);
    return()=>{live=false;window.clearTimeout(timer);};
  },[config,selected,areas]);
  async function saveArea(e:React.FormEvent){e.preventDefault();setBusy(true);setError("");setNotice("");try{await toolingApi.saveArea(area,editing);setAreas(await toolingApi.adminAreas());setSelected("");setEditing(undefined);setArea(blank);setNotice(l("saved"));}catch{setError(l("error"));}finally{setBusy(false);}}
  async function saveNaming(e:React.FormEvent){e.preventDefault();if(!config)return;setBusy(true);setError("");setNotice("");try{const result=await toolingApi.saveNaming(config);setConfig(result);setSaved(result);setNotice(l("saved"));}catch{setError(l("error"));}finally{setBusy(false);}}
  return <div className="tl-form">
    {error&&<p className="tl-error" role="alert">{error}</p>}{notice&&<p className="tl-notice" role="status">{notice}</p>}
    <section className="tl-card tl-form"><h3>{l("catalog")}</h3><small>{l("hint")}</small>{sourceError&&<p className="tl-error">{l("error")} <button type="button" onClick={loadSource}>{t("tooling.retry")}</button></p>}
      <form className="tl-form" onSubmit={saveArea}><div className="tl-settings-grid"><label>{l("area")} · Q-Wall<select required disabled={busy||!!(areas.find(a=>a.id===editing)?.qwall_bu_id)} value={area.qwall_bu_id??""} onChange={e=>setArea({...area,qwall_bu_id:e.target.value?Number(e.target.value):null})}><option value="">—</option>{source.filter(u=>!areas.some(a=>a.qwall_bu_id===u.bu_id&&a.id!==editing)).map(u=><option key={u.bu_id} value={u.bu_id}>{u.bu_name}</option>)}{area.qwall_bu_id&&!source.some(u=>u.bu_id===area.qwall_bu_id)&&<option value={area.qwall_bu_id}>{areas.find(a=>a.id===editing)?.name}</option>}</select></label><label>{l("prefix")}<input required maxLength={40} value={area.prefix} onChange={e=>setArea({...area,prefix:e.target.value})}/></label></div><label className="tl-inline-check"><input type="checkbox" checked={area.is_active} onChange={e=>setArea({...area,is_active:e.target.checked})}/>{l("active")}</label><div className="tl-row tl-end"><button type="button" onClick={()=>{setArea(blank);setEditing(undefined);}}>{l("clear")}</button><button className="tl-primary" disabled={busy||!area.qwall_bu_id}>{l(editing===undefined?"add":"save")}</button></div></form>
      <div className="tl-table-scroll"><table><thead><tr><th>{l("area")}</th><th>{l("prefix")}</th><th>{l("last")}</th><th>{t("tooling.status")}</th><th></th></tr></thead><tbody>{areas.map(a=><tr key={a.id}><td>{a.name}</td><td><code>{a.prefix}</code></td><td>{a.last_value}</td><td><span className={a.is_active?"tl-active":"tl-inactive"}>{l(a.is_active?"active":"inactive")}</span></td><td><button type="button" disabled={busy} onClick={()=>{setEditing(a.id);setArea({qwall_bu_id:a.qwall_bu_id,prefix:a.prefix,is_active:a.is_active});}}>{l("edit")}</button></td></tr>)}</tbody></table></div>
    </section>
    {config&&<form className="tl-card tl-form" onSubmit={saveNaming}><h3>{l("configuration")}</h3><small>{t("tooling.settings.namingHint")}</small>
    <div className="tl-naming-modes">{(["global","area","combined"] as const).map(m=><label key={m} className={config.naming_mode===m?"tl-mode-selected":""}><input type="radio" name="naming_mode" checked={config.naming_mode===m} disabled={busy} onChange={()=>setConfig({...config,naming_mode:m})}/><span><strong>{l(m)}</strong><small>{m==="global"?"fix_SSI_001":m==="area"?"JD-001":"fix_JD_001"}</small></span></label>)}</div>
    <div className="tl-settings-grid">{config.naming_mode==="global"?<TemplateEditor field="code_template" value={config.code_template} disabled={busy} change={v=>setConfig({...config,code_template:v})}/>:<AreaTemplateEditor key={config.naming_mode} title={l(config.naming_mode==="area"?"areaTemplate":"combinedTemplate")} value={config.naming_mode==="area"?config.area_template:config.combined_template} disabled={busy} change={v=>setConfig({...config,[config.naming_mode==="area"?"area_template":"combined_template"]:v})}/>}<TemplateEditor field="revision_template" value={config.revision_template} disabled={busy} change={v=>setConfig({...config,revision_template:v})}/></div>
    <div className="tl-settings-grid"><label>{l("childDigits")}<select disabled={busy} value={config.child_digits} onChange={e=>setConfig({...config,child_digits:Number(e.target.value)})}>{Array.from({length:9},(_,i)=><option key={i+1}>{i+1}</option>)}</select></label>
    {config.naming_mode!=="global"&&<label>{l("area")} · {l("preview")}<select value={selected} onChange={e=>setSelected(e.target.value)}><option value="">—</option>{areas.filter(a=>a.is_active).map(a=><option key={a.id} value={a.id}>{a.name} · {a.prefix}</option>)}</select></label>}</div>
    <div className="tl-settings-preview"><div><small>{l("preview")}</small><strong>{previewBusy?t("tooling.loading"):preview?.full_name||"—"}</strong>{preview&&<div className="tl-hierarchy-preview"><div>↳ {preview.child}</div><div>　↳ {preview.nested}</div><div>↳ {preview.code+"-"+String(2).padStart(config.child_digits,"0")}</div></div>}{previewError&&<small className="tl-error">{l("error")}</small>}</div><div><small>{l("next")}</small><strong>{preview?.next_sequence||"—"}</strong></div></div><small>{t("tooling.settings.previewHint")}</small>
    <div className="tl-row tl-end"><button type="button" disabled={busy||!saved} onClick={()=>{if(saved)setConfig(saved);}}>{t("tooling.settings.discard")}</button><button className="tl-primary" disabled={busy||previewBusy||!preview||JSON.stringify(config)===JSON.stringify(saved)}>{l("save")}</button></div></form>}
  </div>;
}
