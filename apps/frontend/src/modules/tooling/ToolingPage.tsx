import { useEffect, useState, useRef } from "react";
import { useTranslation } from "react-i18next";
import { Box, Plus, Search, ChevronRight, X, Download, FolderOpen, ImagePlus } from "lucide-react";
import { useAuthStore } from "../../store/authStore";
import { toolingApi } from "./api";
import type { BU, PN, Fixture, FixtureDetail, Summary, ApplicationInput, Upload } from "./api";
import "./tooling.css";

const blank = ():ApplicationInput => ({bu_id:null,all_clients:false,pn_ids:[],station:"",equipment_code:""});
const fmt=(value:string)=>new Date(value).toLocaleString();

function ApplicationFields({value,units,change,remove}:{value:ApplicationInput;units:BU[];change:(v:ApplicationInput)=>void;remove?:()=>void}) {
  const {t}=useTranslation();const l=(k:string)=>t("tooling."+k);
  const [parts,setParts]=useState<PN[]>([]);const [error,setError]=useState(false);const [loading,setLoading]=useState(false);
  useEffect(()=>{let live=true;setParts([]);setError(false);setLoading(false);if(value.bu_id){setLoading(true);toolingApi.parts(value.bu_id).then(r=>{if(live)setParts(r);}).catch(()=>{if(live)setError(true);}).finally(()=>{if(live)setLoading(false);});}return()=>{live=false;};},[value.bu_id]);
  const set=(patch:Partial<ApplicationInput>)=>change({...value,...patch});
  return <div className="tl-application">
    <div className="tl-row"><strong>{l("applications")}</strong>{remove&&<button type="button" className="tl-icon" onClick={remove} aria-label={l("remove")}><X size={16}/></button>}</div>
    <label>{l("customer")} *<select required value={value.all_clients?"all":value.bu_id??""} onChange={e=>set({all_clients:e.target.value==="all",bu_id:e.target.value&&e.target.value!=="all"?Number(e.target.value):null,pn_ids:[]})}><option value="">{l("selectCustomer")}</option><option value="all">{l("allClients")}</option>{units.map(b=><option key={b.bu_id} value={b.bu_id}>{b.bu_name}</option>)}</select></label>
    <label>{l("pn")}</label>
    <details className="tl-checklist"><summary>{value.pn_ids.length?value.pn_ids.length+" "+l("selected"):l("selectPn")}</summary>
      <div className="tl-options">{loading?<span>{l("loading")}</span>:error?<span className="tl-error">{l("catalogError")}</span>:!value.bu_id?<span>{value.all_clients?l("allClients"):l("selectCustomer")}</span>:<>
      <label><input type="checkbox" checked={parts.length>0&&parts.every(p=>value.pn_ids.includes(p.pn_id))} onChange={e=>set({pn_ids:e.target.checked?parts.map(p=>p.pn_id):[]})}/>{l("selectAll")}</label>
      {parts.map(p=><label key={p.pn_id}><input type="checkbox" checked={value.pn_ids.includes(p.pn_id)} onChange={e=>set({pn_ids:e.target.checked?[...value.pn_ids,p.pn_id]:value.pn_ids.filter(id=>id!==p.pn_id)})}/>{p.ssiPN}</label>)}</>}</div>
    </details>
    <div className="tl-grid2"><label>{l("station")}<input value={value.station} onChange={e=>set({station:e.target.value})}/></label><label>{l("equipment")}<input value={value.equipment_code} onChange={e=>set({equipment_code:e.target.value})}/></label></div>
  </div>;
}

function Modal({title,close,children}:{title:string;close:()=>void;children:React.ReactNode}) {
  return <div className="tl-overlay"><section className="tl-modal" role="dialog" aria-modal="true" aria-label={title}><header className="tl-row"><h2>{title}</h2><button className="tl-icon" aria-label="Close" onClick={close}><X size={20}/></button></header>{children}</section></div>;
}

function CreateForm({units,close,done}:{units:BU[];close:()=>void;done:(id:number,message:string)=>void}) {
  const {t}=useTranslation();const l=(k:string)=>t("tooling."+k);
  const [name,setName]=useState("");const [description,setDescription]=useState("");const [apps,setApps]=useState([blank()]);
  const [uploads,setUploads]=useState<Upload[]>([]);const [images,setImages]=useState<File[]>([]);const [preview,setPreview]=useState("");
  const [error,setError]=useState("");const [busy,setBusy]=useState(false);const folder=useRef<HTMLInputElement>(null);
  useEffect(()=>{let live=true;toolingApi.preview().then(r=>{if(live)setPreview(r.full_name);}).catch(()=>{});if(folder.current)folder.current.setAttribute("webkitdirectory","");return()=>{live=false;};},[]);
  function add(files:FileList|null){if(!files)return;const next=Array.from(files).map(file=>({file,path:file.webkitRelativePath?file.webkitRelativePath.split("/").slice(1).join("/"):file.name}));setUploads(old=>[...old,...next]);}
  async function submit(e:React.FormEvent){e.preventDefault();setError("");if(!name.trim()||!description.trim()||!uploads.length||apps.some(a=>!a.all_clients&&!a.bu_id)){setError(l("required"));return;}if(new Set(uploads.map(a=>a.path.toLowerCase())).size!==uploads.length){setError(l("duplicate"));return;}setBusy(true);try{const r=await toolingApi.create({name,description,applications:apps},uploads);let message=l("createSuccess");if(images.length){try{await toolingApi.uploadImages(r.id,images);}catch{message=l("imageError");}}done(r.id,message);}catch{setError(l("error"));}finally{setBusy(false);}}
  return <Modal title={l("new")} close={()=>{if(!busy)close();}}><form onSubmit={submit} className="tl-form"><div className="tl-preview"><small>{l("preview")}</small><strong>{preview||"—"}</strong></div>
    <label>{l("name")} *<input required maxLength={255} value={name} onChange={e=>setName(e.target.value)}/></label>
    <label>{l("description")} *<textarea required rows={3} value={description} onChange={e=>setDescription(e.target.value)}/></label>
    <div className="tl-row"><h3>{l("applications")}</h3><button type="button" onClick={()=>setApps(a=>[...a,blank()])}><Plus size={15}/>{l("addApplication")}</button></div>
    {apps.map((a,i)=><ApplicationFields key={i} value={a} units={units} change={v=>setApps(old=>old.map((x,j)=>j===i?v:x))} remove={apps.length>1?()=>setApps(old=>old.filter((_,j)=>i!==j)):undefined}/>)}
    <label>{l("files")} *</label><div className="tl-row tl-wrap"><label className="tl-upload"><FolderOpen size={16}/>{l("selectFiles")}<input type="file" multiple onChange={e=>{add(e.target.files);e.target.value="";}}/></label><label className="tl-upload">{l("selectFolder")}<input type="file" ref={folder} multiple onChange={e=>{add(e.target.files);e.target.value="";}}/></label></div><small>{l("folderHint")}</small>
    {uploads.map((u,i)=><div className="tl-file" key={i}>{u.path}<button type="button" className="tl-icon" onClick={()=>setUploads(a=>a.filter((_,j)=>i!==j))}><X size={14}/></button></div>)}
    <label>{l("images")}</label><label className="tl-upload"><ImagePlus size={16}/>{l("selectFiles")}<input type="file" multiple accept="image/png,image/jpeg,image/webp,image/gif" onChange={e=>{setImages(a=>[...a,...Array.from(e.target.files||[])]);e.target.value="";}}/></label>
    {images.map((f,i)=><div className="tl-file" key={i}>{f.name}<button type="button" className="tl-icon" onClick={()=>setImages(a=>a.filter((_,j)=>i!==j))}><X size={14}/></button></div>)}
    {error&&<p role="alert" className="tl-error">{error}</p>}
    <footer className="tl-row tl-end"><button type="button" disabled={busy} onClick={close}>{l("cancel")}</button><button className="tl-primary" disabled={busy}>{busy?l("loading"):l("save")}</button></footer>
  </form></Modal>;
}

function GalleryImage({fixture,image,name}:{fixture:number;image:number;name:string}) {
  const [src,setSrc]=useState("");const [failed,setFailed]=useState(false);const {t}=useTranslation();
  useEffect(()=>{let live=true;let url="";toolingApi.image(fixture,image).then(blob=>{if(live){url=URL.createObjectURL(blob);setSrc(url);}}).catch(()=>{if(live)setFailed(true);});return()=>{live=false;if(url)URL.revokeObjectURL(url);};},[fixture,image]);
  return <figure>{src?<img src={src} alt={name}/>:<small>{failed?t("tooling.error"):t("tooling.loading")}</small>}<figcaption>{name}</figcaption></figure>;
}

function Detail({id,close}:{id:number;close:()=>void}) {
  const {t}=useTranslation();const l=(k:string)=>t("tooling."+k);const [data,setData]=useState<FixtureDetail|null>(null);const [error,setError]=useState("");
  useEffect(()=>{let live=true;toolingApi.detail(id).then(r=>{if(live)setData(r);}).catch(()=>{if(live)setError(l("error"));});return()=>{live=false;};},[id]);
  return <Modal title={data?data.code:l("detail")} close={close}>{error&&<p className="tl-error" role="alert">{error}</p>}{!data&&!error&&<p>{l("loading")}</p>}{data&&<div className="tl-form"><div className="tl-row"><h2>{data.name}</h2><span className={data.is_active?"tl-active":"tl-inactive"}>{l(data.is_active?"active":"inactive")}</span></div><p>{data.description}</p><small>{l("createdBy")}: {data.created_by_name}</small>{!data.is_active&&<p className="tl-error">{l("readOnly")}</p>}
    <h3>{l("applications")}</h3>{data.applications.map(a=><div className="tl-application" key={a.id}><strong>{a.all_clients?l("allClients"):a.customer_name}</strong><div>{a.part_numbers.map(p=>p.ssiPN).join(", ")||l("noPn")}</div><small>{l("station")}: {a.station||"—"} · {l("equipment")}: {a.equipment_code||"—"}</small></div>)}
    <h3>{l("gallery")}</h3><div className="tl-gallery">{data.images.map(a=><GalleryImage key={a.id} fixture={id} image={a.id} name={a.original_name}/>)}</div>{!data.images.length&&<small>{l("noImages")}</small>}
    <h3>{l("history")}</h3>{data.revisions.map(r=><div className="tl-application" key={r.id}><div className="tl-row"><strong>{r.label} {r.number===data.current_revision?.number&&<small>· {l("current")}</small>}</strong><button disabled={!data.is_active} onClick={()=>toolingApi.download(id,r.id,data.code+"_"+r.label+".zip").catch(()=>setError(l("error")))}><Download size={15}/>{l("zip")}</button></div><small>{r.created_by_name} · {fmt(r.created_at)}</small><p>{r.reason}</p>{r.files.map(f=><div className="tl-file" key={f.id}><span>{f.relative_path}</span><button disabled={!data.is_active} onClick={()=>toolingApi.download(id,r.id,f.relative_path.split("/").pop()||f.relative_path,f.id).catch(()=>setError(l("error")))}><Download size={14}/>{l("download")}</button></div>)}</div>)}
  </div>}</Modal>;
}

export default function ToolingPage(){
  const {t}=useTranslation();const l=(k:string)=>t("tooling."+k);const canCreate=useAuthStore(s=>s.hasPermission("tooling","create"));
  const [units,setUnits]=useState<BU[]>([]);const [summary,setSummary]=useState<Summary|null>(null);const [rows,setRows]=useState<Fixture[]>([]);
  const [search,setSearch]=useState("");const [status,setStatus]=useState("");const [bu,setBu]=useState("");const [page,setPage]=useState(1);const [count,setCount]=useState(0);const [hasNext,setHasNext]=useState(false);
  const [loading,setLoading]=useState(true);const [error,setError]=useState(false);const [catalogError,setCatalogError]=useState(false);const [refresh,setRefresh]=useState(0);const [creating,setCreating]=useState(false);const [selected,setSelected]=useState<number|null>(null);const [notice,setNotice]=useState("");
  useEffect(()=>{let live=true;setCatalogError(false);toolingApi.units().then(r=>{if(live)setUnits(r);}).catch(()=>{if(live)setCatalogError(true);});toolingApi.summary().then(r=>{if(live)setSummary(r);}).catch(()=>{if(live)setSummary(null);});return()=>{live=false;};},[refresh]);
  useEffect(()=>{let live=true;setLoading(true);setError(false);const timer=window.setTimeout(()=>{toolingApi.list({search,status,bu_id:bu,page}).then(r=>{if(live){setRows(r.results);setCount(r.count);setHasNext(!!r.next);}}).catch(()=>{if(live)setError(true);}).finally(()=>{if(live)setLoading(false);});},200);return()=>{live=false;window.clearTimeout(timer);};},[search,status,bu,page,refresh]);
  return <div className="tl-page"><header className="tl-row tl-wrap"><div><h1>{l("title")}</h1><p>{l("subtitle")}</p></div>{canCreate&&<button className="tl-primary" onClick={()=>setCreating(true)}><Plus size={18}/>{l("new")}</button>}</header>
    <div className="tl-kpis">{(["total","active","inactive"] as const).map(k=><div className="tl-card" key={k}><small>{l(k)}</small><strong>{summary?.[k]??"—"}</strong></div>)}</div>
    {notice&&<p role="status" className="tl-notice">{notice}</p>}{catalogError&&<p className="tl-error">{l("catalogError")} <button onClick={()=>setRefresh(n=>n+1)}>{l("retry")}</button></p>}
    <section className="tl-card"><div className="tl-filters"><label className="tl-search"><Search size={17}/><input placeholder={l("search")} aria-label={l("search")} value={search} onChange={e=>{setSearch(e.target.value);setPage(1);}}/></label><select aria-label={l("customer")} value={bu} onChange={e=>{setBu(e.target.value);setPage(1);}}><option value="">{l("allClients")}</option><option value="all">{l("allClients")} · {l("applications")}</option>{units.map(u=><option key={u.bu_id} value={u.bu_id}>{u.bu_name}</option>)}</select><select aria-label={l("status")} value={status} onChange={e=>{setStatus(e.target.value);setPage(1);}}><option value="">{l("allStatuses")}</option><option value="active">{l("active")}</option><option value="inactive">{l("inactive")}</option></select></div>
    {loading?<p>{l("loading")}</p>:error?<p className="tl-error">{l("error")} <button onClick={()=>setRefresh(n=>n+1)}>{l("retry")}</button></p>:!rows.length?<div className="tl-empty"><Box size={32}/><p>{l("empty")}</p></div>:<div className="tl-table-scroll"><table><thead><tr>{["code","customer","revision","createdBy","updated","status"].map(k=><th key={k}>{l(k)}</th>)}<th/></tr></thead><tbody>{rows.map(r=><tr key={r.id}><td><strong>{r.code}</strong><small>{r.name}</small></td><td>{Array.from(new Set(r.applications.map(a=>a.all_clients?l("allClients"):a.customer_name))).join(", ")||"—"}</td><td>{r.current_revision?.label||"—"}</td><td>{r.created_by_name}</td><td>{fmt(r.updated_at)}</td><td><span className={r.is_active?"tl-active":"tl-inactive"}>{l(r.is_active?"active":"inactive")}</span></td><td><button className="tl-icon" aria-label={l("open")+" "+r.code} onClick={()=>setSelected(r.id)}><ChevronRight size={20}/></button></td></tr>)}</tbody></table></div>}
    <footer className="tl-row"><small>{count} {l("count")}</small><div className="tl-row"><button disabled={page===1||loading} onClick={()=>setPage(p=>p-1)}>{l("previous")}</button><span>{l("page")} {page}</span><button disabled={!hasNext||loading} onClick={()=>setPage(p=>p+1)}>{l("next")}</button></div></footer></section>
    {creating&&<CreateForm units={units} close={()=>setCreating(false)} done={(id,msg)=>{setCreating(false);setNotice(msg);setPage(1);setRefresh(n=>n+1);setSelected(id);}}/>}{selected!==null&&<Detail key={selected} id={selected} close={()=>setSelected(null)}/>}
  </div>;
}
