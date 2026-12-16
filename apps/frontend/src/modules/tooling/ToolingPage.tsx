import { useEffect, useState, useRef } from "react";
import { useNavigate, useParams, useLocation } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { Box, Plus, Search, ChevronRight, ChevronLeft, ArrowLeft, X, Download, FolderOpen, ImagePlus, ChevronDown, Images, GitBranch, Pencil, Power, History, Maximize2, Trash2 } from "lucide-react";
import { useAuthStore } from "../../store/authStore";
import { toolingApi } from "./api";
import type { BU, PN, Fixture, FixtureDetail, Summary, ApplicationInput, Upload, ActivityEvent, RefImage, AssemblyNode } from "./api";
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
    <div className="tl-application-fields"><label>{l("customer")} *<select required value={value.all_clients?"all":value.bu_id??""} onChange={e=>set({all_clients:e.target.value==="all",bu_id:e.target.value&&e.target.value!=="all"?Number(e.target.value):null,pn_ids:[]})}><option value="">{l("selectCustomer")}</option><option value="all">{l("allClients")}</option>{units.map(b=><option key={b.bu_id} value={b.bu_id}>{b.bu_name}</option>)}</select></label>
    <div className="tl-pn-field"><label>{l("pn")}</label>
    <details className="tl-checklist"><summary>{value.pn_ids.length?value.pn_ids.length+" "+l("selected"):l("selectPn")}</summary>
      <div className="tl-options">{loading?<span>{l("loading")}</span>:error?<span className="tl-error">{l("catalogError")}</span>:!value.bu_id?<span>{value.all_clients?l("allClients"):l("selectCustomer")}</span>:<>
      <label><input type="checkbox" checked={parts.length>0&&parts.every(p=>value.pn_ids.includes(p.pn_id))} onChange={e=>set({pn_ids:e.target.checked?parts.map(p=>p.pn_id):[]})}/>{l("selectAll")}</label>
      {parts.map(p=><label key={p.pn_id}><input type="checkbox" checked={value.pn_ids.includes(p.pn_id)} onChange={e=>set({pn_ids:e.target.checked?[...value.pn_ids,p.pn_id]:value.pn_ids.filter(id=>id!==p.pn_id)})}/>{p.ssiPN}</label>)}</>}</div>
    </details></div>
    <div className="tl-grid2"><label>{l("station")}<input value={value.station} onChange={e=>set({station:e.target.value})}/></label><label>{l("equipment")}<input value={value.equipment_code} onChange={e=>set({equipment_code:e.target.value})}/></label></div></div>
  </div>;
}

function PageFrame({title,close,children,backLabel}:{title:string;close:()=>void;children:React.ReactNode;backLabel?:string}) {
  const {t}=useTranslation();
  return <div className="tl-page"><header className="tl-row tl-wrap"><div><button type="button" onClick={close}><ArrowLeft size={16}/>{backLabel||t("tooling.back")}</button><h1 className="tl-page-heading">{title}</h1></div></header><section className="tl-card tl-full-page">{children}</section></div>;
}

function LocalImage({file}:{file:File}) {
  const [src,setSrc]=useState("");
  useEffect(()=>{const url=URL.createObjectURL(file);setSrc(url);return()=>URL.revokeObjectURL(url);},[file]);
  return src?<img src={src} alt={file.name}/>:null;
}

function SelectedImages({images,change,compact=false}:{images:File[];change:(files:File[])=>void;compact?:boolean}) {
  const {t}=useTranslation();const l=(k:string)=>t("tooling."+k);
  const picker=useRef<HTMLInputElement>(null);
  function selected(e:React.ChangeEvent<HTMLInputElement>){const chosen=Array.from(e.currentTarget.files||[]);change([...images,...chosen]);e.currentTarget.value="";}
  return <>{compact?<div className="tl-picker-actions"><button type="button" onClick={()=>picker.current?.click()}><ImagePlus size={16}/>{l("selectFiles")}</button><input ref={picker} aria-label={l("images")} type="file" multiple hidden accept="image/png,image/jpeg,image/webp,image/gif" onChange={selected}/><small>{images.length} {l("imagesSelected")}</small></div>:<><label className="tl-upload"><ImagePlus size={16}/>{l("selectFiles")}<input aria-label={l("images")} type="file" multiple accept="image/png,image/jpeg,image/webp,image/gif" onChange={selected}/></label><small>{images.length} {l("imagesSelected")}</small></>}
    <div className="tl-gallery tl-selected-images">{images.map((file,i)=><figure key={i}><LocalImage file={file}/><figcaption>{file.name}</figcaption><button type="button" onClick={()=>change(images.filter((_,j)=>j!==i))}><X size={14}/>{l("remove")}</button></figure>)}</div></>;
}

function DesignPicker({add,disabled=false,compact=false}:{add:(files:File[])=>void;disabled?:boolean;compact?:boolean}){
  const {t}=useTranslation();const files=useRef<HTMLInputElement>(null);const folder=useRef<HTMLInputElement>(null);
  useEffect(()=>{folder.current?.setAttribute("webkitdirectory","");},[]);
  function selected(e:React.ChangeEvent<HTMLInputElement>){
    const chosen=Array.from(e.currentTarget.files||[]);
    e.currentTarget.value="";
    if(chosen.length)add(chosen);
  }
  return <div className={compact?"tl-picker-actions":"tl-row tl-wrap"}>
    <button type="button" disabled={disabled} onClick={()=>files.current?.click()}><FolderOpen size={16}/>{t("tooling.selectFiles")}</button>
    <button type="button" disabled={disabled} onClick={()=>folder.current?.click()}>{t("tooling.selectFolder")}</button>
    <input ref={files} type="file" multiple hidden disabled={disabled} onChange={selected}/>
    <input ref={folder} type="file" multiple hidden disabled={disabled} onChange={selected}/>
  </div>;
}

function CreateForm({units,close,done}:{units:BU[];close:()=>void;done:(id:number,message:string)=>void}) {
  const {t}=useTranslation();const l=(k:string)=>t("tooling."+k);
  const [name,setName]=useState("");const [description,setDescription]=useState("");const [grouping,setGrouping]=useState(false);const [apps,setApps]=useState([blank()]);
  const [uploads,setUploads]=useState<Upload[]>([]);const [images,setImages]=useState<File[]>([]);const [preview,setPreview]=useState("");
  const [areaId,setAreaId]=useState("");const [areaCatalog,setAreaCatalog]=useState<Awaited<ReturnType<typeof toolingApi.areas>>|null>(null);
  const [registered,setRegistered]=useState<number|null>(null);const [error,setError]=useState("");const [busy,setBusy]=useState(false);
  useEffect(()=>{let live=true;toolingApi.areas().then(r=>{if(live)setAreaCatalog(r);}).catch(()=>{if(live)setError(l("error"));});return()=>{live=false;};},[]);
  useEffect(()=>{if(!areaCatalog)return;let live=true;setPreview("");if(areaCatalog.naming_mode!=="global"&&!areaId)return;toolingApi.preview(areaId?Number(areaId):undefined).then(r=>{if(live)setPreview(r.full_name);}).catch(()=>{if(live)setError(l("error"));});return()=>{live=false;};},[areaCatalog,areaId]);
  function add(files:File[]){if(!files.length)return;const next=Array.from(files).map(file=>({file,path:file.webkitRelativePath?file.webkitRelativePath.split("/").slice(1).join("/"):file.name}));setUploads(old=>[...old,...next]);}
  async function submit(e:React.FormEvent){e.preventDefault();setError("");if(!registered&&(!areaCatalog||!preview||!name.trim()||!description.trim()||(!grouping&&!uploads.length)||apps.some(a=>!a.all_clients&&!a.bu_id))){setError(l("required"));return;}if(!registered&&new Set(uploads.map(a=>a.path.toLowerCase())).size!==uploads.length){setError(l("duplicate"));return;}setBusy(true);let id=registered;try{if(id===null){const r=await toolingApi.create({name,description,applications:apps,area_id:areaId?Number(areaId):undefined,grouping},uploads);id=r.id;setRegistered(id);}if(images.length)await toolingApi.uploadImages(id,images);done(id,l("createSuccess"));}catch{setError(id!==null?l("imageRetryError"):l("error"));}finally{setBusy(false);}}

  return <PageFrame title={l("new")} close={()=>{if(!busy){if(registered!==null)done(registered,l("imageError"));else close();}}}><form onSubmit={submit} className="tl-form tl-create-form">{registered!==null?<p className="tl-notice" role="status">{l("fixtureSavedImagesPending")}</p>:null}<div className="tl-create-top"><div className="tl-preview"><small>{l("preview")}</small><strong>{preview||"—"}</strong></div><fieldset className="tl-fieldset tl-create-images" disabled={busy}><label>{l("images")}</label><SelectedImages images={images} change={setImages} compact/></fieldset></div><fieldset disabled={busy||registered!==null} className="tl-fieldset"><div className={"tl-create-identity"+(areaCatalog?"":" tl-create-identity-no-area")}>{areaCatalog&&<label>{t("tooling.namingAreas.area")}<select required={areaCatalog.naming_mode!=="global"} value={areaId} onChange={e=>setAreaId(e.target.value)}><option value="">—</option>{areaCatalog.areas.map(a=><option key={a.id} value={a.id}>{a.name} · {a.prefix}</option>)}</select></label>}
    <label>{l("name")} *<input required maxLength={255} value={name} onChange={e=>setName(e.target.value)}/></label>
    <label>{l("description")} *<textarea required rows={1} value={description} onChange={e=>setDescription(e.target.value)}/></label></div>
    </fieldset>
    <fieldset disabled={busy||registered!==null} className="tl-fieldset"><div className="tl-row"><h3>{l("applications")}</h3><button type="button" onClick={()=>setApps(a=>[...a,blank()])}><Plus size={15}/>{l("addApplication")}</button></div>
    {apps.map((a,i)=><ApplicationFields key={i} value={a} units={units} change={v=>setApps(old=>old.map((x,j)=>j===i?v:x))} remove={apps.length>1?()=>setApps(old=>old.filter((_,j)=>i!==j)):undefined}/>)}
    <label className="tl-inline-check"><input type="checkbox" checked={grouping} onChange={e=>setGrouping(e.target.checked)}/>{l("grouping")}</label><label>{l("files")}{grouping?"":" *"}</label><DesignPicker add={add} disabled={busy} compact/><small>{l("folderHint")}</small>
    {uploads.map((u,i)=><div className="tl-file" key={i}>{u.path}<button type="button" className="tl-icon" onClick={()=>setUploads(a=>a.filter((_,j)=>i!==j))}><X size={14}/></button></div>)}
    </fieldset>
    {error&&<p role="alert" className="tl-error">{error}</p>}
    <footer className="tl-row tl-end"><button type="button" disabled={busy} onClick={()=>registered!==null?done(registered,l("imageError")):close()}>{l(registered!==null?"continueWithoutImages":"cancel")}</button><button type="submit" className="tl-primary" disabled={busy}>{busy?l("loading"):registered!==null?l(images.length?"savePendingImages":"open"):l("save")}</button></footer>
  </form></PageFrame>;
}

function GalleryImage({fixture,image,name,caption=true,onExpand}:{fixture:number;image:number;name:string;caption?:boolean;onExpand?:()=>void}) {
  const [src,setSrc]=useState("");const [failed,setFailed]=useState(false);const {t}=useTranslation();
  useEffect(()=>{let live=true;let url="";toolingApi.image(fixture,image).then(blob=>{if(live){url=URL.createObjectURL(blob);setSrc(url);}}).catch(()=>{if(live)setFailed(true);});return()=>{live=false;if(url)URL.revokeObjectURL(url);};},[fixture,image]);
  return <figure>{src?(onExpand?<button type="button" className="tl-image-expand" aria-label={t("tooling.expandImage")+" "+name} onClick={onExpand}><img src={src} alt={name}/><Maximize2 size={15}/></button>:<img src={src} alt={name}/>):<small>{failed?t("tooling.error"):t("tooling.loading")}</small>}{caption&&<figcaption>{name}</figcaption>}</figure>;
}

function FixtureCard({fixture,onOpen}:{fixture:Fixture;onOpen:()=>void}) {
  const {t}=useTranslation();const l=(k:string)=>t("tooling."+k);const [index,setIndex]=useState(0);
  const [downloading,setDownloading]=useState(false);const [downloadError,setDownloadError]=useState(false);
  const images=fixture.images||[];const current=images[index%Math.max(images.length,1)];
  return <article className="tl-fixture-card"><div className="tl-cover">
    {current?<GalleryImage key={current.id} fixture={fixture.id} image={current.id} name={current.original_name} caption={false}/>:<div className="tl-no-cover"><Box size={40}/><small>{l("noImages")}</small></div>}
    {images.length>1&&<><button className="tl-slide tl-slide-prev" aria-label={l("previousImage")} onClick={()=>setIndex(i=>(i+images.length-1)%images.length)}><ChevronLeft size={19}/></button><button className="tl-slide tl-slide-next" aria-label={l("nextImage")} onClick={()=>setIndex(i=>(i+1)%images.length)}><ChevronRight size={19}/></button></>}
    <button type="button" className="tl-quick-download" disabled={!fixture.effective_active||!fixture.current_revision?.id||downloading} aria-label={l("downloadAssembly")} title={l("downloadAssembly")} onClick={async()=>{const r=fixture.current_revision;if(!r?.id)return;setDownloading(true);setDownloadError(false);try{await toolingApi.downloadAssembly(fixture.id,fixture.code+"_"+r.label+"_assembly.zip");}catch{setDownloadError(true);}finally{setDownloading(false);}}}><Download size={17}/></button>
    {!!images.length&&<span className="tl-image-count">{index%images.length+1} / {images.length}</span>}
  </div><div className="tl-fixture-body"><div className="tl-row"><small>{fixture.code}</small><span className={fixture.is_active?"tl-active":"tl-inactive"}>{l(fixture.is_active?"active":"inactive")}</span></div><h3>{fixture.name}</h3><p className="tl-card-description">{fixture.description}</p><small>{Array.from(new Set(fixture.applications.map(a=>a.all_clients?l("allClients"):a.customer_name))).join(", ")||"—"}</small><div className="tl-row"><strong>{fixture.current_revision?.label||"—"}</strong><button className="tl-open" onClick={onOpen}>{l("open")}<ChevronRight size={15}/></button></div>{downloadError&&<small role="alert" className="tl-error">{l("error")}</small>}</div></article>;
}

function ActivityHistory({id,refresh}:{id:number;refresh:number}){
  const {t,i18n}=useTranslation();const l=(k:string)=>t("tooling."+k);
  const [open,setOpen]=useState(false);const [page,setPage]=useState(1);const [events,setEvents]=useState<ActivityEvent[]>([]);const [next,setNext]=useState(false);const [count,setCount]=useState<number|null>(null);const [loading,setLoading]=useState(false);const [error,setError]=useState(false);const [retry,setRetry]=useState(0);
  useEffect(()=>{if(!open)return;let live=true;setLoading(true);setError(false);toolingApi.activity(id,page).then(r=>{if(live){setEvents(r.results);setCount(r.count);setNext(!!r.next);}}).catch(()=>{if(live)setError(true);}).finally(()=>{if(live)setLoading(false);});return()=>{live=false;};},[id,page,open,refresh,retry]);
  const object=(v:unknown):Record<string,unknown>=>v&&typeof v==="object"&&!Array.isArray(v)?v as Record<string,unknown>:{};
  const field=(k:string)=>t("tooling.auditFields."+k,{defaultValue:k});
  const value=(v:unknown):string=>{if(v===null||v===undefined||v==="")return "—";if(typeof v==="boolean")return l(v?"yes":"no");if(Array.isArray(v))return v.length?v.map(value).join(" · "):"—";if(typeof v==="object")return Object.entries(v as Record<string,unknown>).map(([k,x])=>field(k)+": "+value(x)).join("; ");return String(v);};
  const same=(a:unknown,b:unknown):boolean=>{if(a===b)return true;if(Array.isArray(a)&&Array.isArray(b))return a.length===b.length&&a.every((x,i)=>same(x,b[i]));if(a&&b&&typeof a==="object"&&typeof b==="object"&&!Array.isArray(a)&&!Array.isArray(b)){const x=object(a),y=object(b);return Object.keys(x).length===Object.keys(y).length&&Object.keys(x).every(k=>Object.prototype.hasOwnProperty.call(y,k)&&same(x[k],y[k]));}return false;};
  const changes=(d:Record<string,unknown>)=>{const before=object(d.before),after=object(d.after);return Array.from(new Set([...Object.keys(before),...Object.keys(after)])).filter(k=>!same(before[k],after[k])).map(k=>({key:k,before:before[k],after:after[k]}));};
  const numberOf=(x:unknown)=>Array.isArray(x)?x.length:0;
  function summary(event:ActivityEvent){
    const d=event.details||{}, rev=typeof d.revision==="string"?d.revision:"";
    switch(event.action){
      case "CREATED":return [rev,t("tooling.filesUploaded",{count:numberOf(d.uploaded)})].filter(Boolean).join(" · ");
      case "REVISION_CREATED":return [rev,typeof d.reason==="string"?d.reason:""].filter(Boolean).join(" · ");
      case "FILE_DOWNLOADED":return [rev,value(d.download_name||d.file)].filter(Boolean).join(" · ");
      case "REVISION_DOWNLOADED":return [rev,String(d.format||"ZIP").toUpperCase()].filter(Boolean).join(" · ");
      case "ASSEMBLY_DOWNLOADED":return [rev,l("components")+": "+value(d.nodes),l("files")+": "+value(d.files)].join(" · ");
      case "IMAGES_ADDED":return t("tooling.imagesAddedCount",{count:numberOf(d.images)});
      case "IMAGE_REMOVED":return value(d.name);
      case "METADATA_UPDATED":return changes(d).map(c=>field(c.key)).join(", ")||"—";
      case "DEACTIVATED":return l("active")+" → "+l("inactive")+(typeof d.affected_descendants==="number"?" · "+t("tooling.affectedDescendants",{count:d.affected_descendants}):"");
      case "REACTIVATED":return l("inactive")+" → "+l("active")+(typeof d.affected_descendants==="number"?" · "+t("tooling.affectedDescendants",{count:d.affected_descendants}):"");
      case "COMPONENT_ADDED":return value(d.component)+" · "+l("quantity")+": "+value(d.quantity);
      case "COMPONENT_QUANTITY_UPDATED":return value(d.component)+" · "+value(d.before)+" → "+value(d.after);
      case "ANCESTOR_BLOCKED":return t("tooling.blockedBy",{code:value(d.ancestor)});
      case "ANCESTOR_UNBLOCKED":return value(d.ancestor)+" · "+l("active");
      case "INHERITED_APPLICATIONS_UPDATED":return value(d.ancestor)+" · "+l("applications");
      default:return "—";
    }
  }
  const date=(d:string)=>new Date(d).toLocaleString(i18n.language,{year:"numeric",month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit",hour12:false});
  return <details className="tl-card tl-disclosure tl-activity" onToggle={e=>{if(e.target===e.currentTarget)setOpen(e.currentTarget.open);}}><summary><History size={17}/><strong>{l("activityHistory")}</strong>{count!==null&&<small>{count}</small>}<ChevronDown className="tl-disclosure-chevron" size={17}/></summary><div className="tl-disclosure-body">
    {loading?<small>{l("loading")}</small>:error?<p role="alert" className="tl-error">{l("error")} <button onClick={()=>setRetry(n=>n+1)}>{l("retry")}</button></p>:!events.length?<small>{l("noActivity")}</small>:<div className="tl-audit-scroll"><table className="tl-audit-table"><thead><tr><th>{l("eventDate")}</th><th>{l("eventAction")}</th><th>{l("eventSummary")}</th><th>{l("eventUser")}</th></tr></thead><tbody>{events.map(event=>{const label=t("tooling.actions."+event.action,{defaultValue:event.action});const tone=event.action==="DEACTIVATED"||event.action==="IMAGE_REMOVED"?"removed":event.action==="CREATED"||event.action==="REVISION_CREATED"||event.action==="REACTIVATED"?"positive":"neutral";return <tr key={event.id}><td className="tl-audit-date">{date(event.created_at)}</td><td><span className={"tl-audit-action "+tone}>{label}</span></td><td className="tl-audit-summary"><span title={summary(event)}>{summary(event)}</span></td><td className="tl-audit-user">{event.actor_name||"—"}</td></tr>;})}</tbody></table></div>}
    {count!==null&&count>0&&(page>1||next)&&<div className="tl-row tl-end tl-audit-pagination"><button disabled={page===1||loading} onClick={()=>{setPage(n=>n-1);}} aria-label={l("previous")}><ChevronLeft size={15}/></button><small>{l("page")} {page}</small><button disabled={!next||loading} onClick={()=>{setPage(n=>n+1);}} aria-label={l("next")}><ChevronRight size={15}/></button></div>}
  </div></details>;
}

function ImageViewer({fixture,images,initial,close}:{fixture:number;images:RefImage[];initial:number;close:()=>void}){
  const {t}=useTranslation();const l=(k:string)=>t("tooling."+k);const [index,setIndex]=useState(initial);const dialog=useRef<HTMLDialogElement>(null);
  useEffect(()=>{const el=dialog.current;if(el&&!el.open)el.showModal();return()=>{if(el?.open)el.close();};},[]);
  const image=images[index];
  return <dialog ref={dialog} className="tl-lightbox" onCancel={e=>{e.preventDefault();close();}} onKeyDown={e=>{if(e.key==="ArrowRight")setIndex(i=>(i+1)%images.length);if(e.key==="ArrowLeft")setIndex(i=>(i+images.length-1)%images.length);}}><div className="tl-row"><strong>{image.original_name}</strong><button className="tl-icon" autoFocus aria-label={l("close")} onClick={close}><X size={22}/></button></div><GalleryImage key={image.id} fixture={fixture} image={image.id} name={image.original_name} caption={false}/><div className="tl-row"><button disabled={images.length<2} onClick={()=>setIndex(i=>(i+images.length-1)%images.length)} aria-label={l("previousImage")}><ChevronLeft size={18}/></button><small>{index+1} / {images.length}</small><button disabled={images.length<2} onClick={()=>setIndex(i=>(i+1)%images.length)} aria-label={l("nextImage")}><ChevronRight size={18}/></button></div></dialog>;
}

function ConfirmAction({message,confirmLabel,onConfirm,onClose,busy}:{message:string;confirmLabel:string;onConfirm:()=>void;onClose:()=>void;busy:boolean}){
  const {t}=useTranslation();const dialog=useRef<HTMLDialogElement>(null);
  useEffect(()=>{const el=dialog.current;if(el&&!el.open)el.showModal();return()=>{if(el?.open)el.close();};},[]);
  return <dialog ref={dialog} className="tl-confirm" onCancel={e=>{e.preventDefault();if(!busy)onClose();}}><h3>{t("tooling.confirmAction")}</h3><p>{message}</p><div className="tl-row tl-end"><button autoFocus disabled={busy} onClick={onClose}>{t("tooling.cancel")}</button><button className="tl-primary" disabled={busy} onClick={onConfirm}>{busy?t("tooling.loading"):confirmLabel}</button></div></dialog>;
}

function HierarchyStatus({node}:{node:Pick<Fixture,"is_active"|"effective_active"|"blocked_by">}){
  const {t}=useTranslation();
  const status=!node.is_active?"inactive":node.effective_active?"active":"blocked";
  return <span className={status==="active"?"tl-active":status==="blocked"?"tl-blocked":"tl-inactive"} title={node.blocked_by?t("tooling.blockedBy",{code:node.blocked_by.code}):undefined}>{t("tooling."+status)}</span>;
}

function ComponentPanel({data,onCreated,onDownloaded}:{data:FixtureDetail;onCreated:()=>void;onDownloaded:()=>void}){
  const {t}=useTranslation();const l=(k:string)=>t("tooling."+k);const navigate=useNavigate();
  const canCreate=useAuthStore(s=>s.hasPermission("tooling","create"));
  const [children,setChildren]=useState<AssemblyNode[]>([]),[target,setTarget]=useState<AssemblyNode|null>(null),[expanded,setExpanded]=useState<Record<number,boolean>>({}),[treeRefresh,setTreeRefresh]=useState(0),[treeLoading,setTreeLoading]=useState(true),[treeError,setTreeError]=useState(false),[error,setError]=useState(""),[busy,setBusy]=useState(false);
  const [name,setName]=useState(""),[description,setDescription]=useState(""),[quantity,setQuantity]=useState("1"),[grouping,setGrouping]=useState(false);
  const [uploads,setUploads]=useState<Upload[]>([]),[images,setImages]=useState<File[]>([]),[preview,setPreview]=useState(""),[registered,setRegistered]=useState<number|null>(null);
  useEffect(()=>{let live=true;setTreeLoading(true);setTreeError(false);toolingApi.assemblyTree(data.id).then(r=>{if(live)setChildren(r);}).catch(()=>{if(live)setTreeError(true);}).finally(()=>{if(live)setTreeLoading(false);});return()=>{live=false;};},[data.id,data.updated_at,treeRefresh]);
  useEffect(()=>{if(!target)return;let live=true;setPreview("");toolingApi.componentPreview(target.id).then(r=>{if(live)setPreview(r.full_name);}).catch(()=>{if(live)setError(l("error"));});return()=>{live=false;};},[target]);
  function add(files:File[]){if(!files.length)return;const next=Array.from(files).map(file=>({file,path:file.webkitRelativePath?file.webkitRelativePath.split("/").slice(1).join("/"):file.name}));setUploads(old=>[...old,...next]);}
  function reset(){setTarget(null);setName("");setDescription("");setQuantity("1");setGrouping(false);setUploads([]);setImages([]);setPreview("");setRegistered(null);setError("");}
  async function submit(e:React.FormEvent){e.preventDefault();if(busy||!target?.effective_active)return;setError("");if(registered===null&&(!preview||!name.trim()||!description.trim()||!Number.isInteger(Number(quantity))||Number(quantity)<1||(!grouping&&!uploads.length)||new Set(uploads.map(u=>u.path.toLowerCase())).size!==uploads.length)){setError(l("required"));return;}
    setBusy(true);let id=registered;
    try{if(id===null){const r=await toolingApi.createComponent(target.id,{name,description,quantity:Number(quantity),grouping},uploads);id=r.id;setRegistered(id);}if(images.length)await toolingApi.uploadImages(id,images);setExpanded(old=>({...old,[target.id]:true}));reset();setTreeRefresh(n=>n+1);onCreated();}catch{setError(id!==null?l("imageRetryError"):l("error"));}finally{setBusy(false);}
  }
  const [downloading,setDownloading]=useState<number|null>(null);
  const [componentSearch,setComponentSearch]=useState("");const [componentStatus,setComponentStatus]=useState("");
  async function downloadNode(node:AssemblyNode){
    if(downloading!==null||!node.effective_active||!node.has_design_files||!node.current_revision)return;
    setDownloading(node.id);setError("");
    try{await toolingApi.download(node.id,node.current_revision.id,node.code+"_"+node.current_revision.label+".zip");onDownloaded();}
    catch{setError(l("error"));}finally{setDownloading(null);}
  }
  const query=componentSearch.trim().toLocaleLowerCase();
  const filtering=!!query||!!componentStatus;
  const statusOf=(node:AssemblyNode)=>!node.is_active?"inactive":node.effective_active?"active":"blocked";
  const matching=children.filter(node=>(!componentStatus||statusOf(node)===componentStatus)&&(!query||[node.code,node.name,node.description,node.current_revision?.label||""].some(v=>v.toLocaleLowerCase().includes(query))));
  const included=new Set<number>([data.id]);
  if(filtering){
    const lookup=new Map(children.map(node=>[node.id,node]));
    for(const node of matching){
      let current:AssemblyNode|undefined=node;
      while(current&&!included.has(current.id)){
        included.add(current.id);
        current=current.parent===null?undefined:lookup.get(current.parent);
      }
    }
  }
  const matchingIds=new Set(matching.map(node=>node.id));
  const byParent=new Map<number,AssemblyNode[]>();
  children.forEach(node=>{if((!filtering||included.has(node.id))&&node.parent!==null){const siblings=byParent.get(node.parent)||[];siblings.push(node);byParent.set(node.parent,siblings);}});
  // Flatten only visible nodes; collapsed branches retain their expansion state.
  const visible:{node:AssemblyNode;depth:number}[]=[];
  const rootNode:AssemblyNode={...data,has_design_files:!!data.revisions.find(r=>r.id===data.current_revision?.id)?.files.length};
  const stack=[{node:rootNode,depth:0}];
  while(stack.length){
    const entry=stack.pop()!;visible.push(entry);
    if(filtering||(expanded[entry.node.id]??entry.depth===0)){
      const next=byParent.get(entry.node.id)||[];
      for(let i=next.length-1;i>=0;i--)stack.push({node:next[i],depth:entry.depth+1});
    }
  }
  function start(node:AssemblyNode){reset();setTarget(node);}
  function expandAll(){setExpanded(Object.fromEntries([data.id,...children.map(node=>node.id)].map(id=>[id,true])));}
  function collapseAll(){setExpanded({[data.id]:true});}
  return <section className="tl-card tl-form"><div className="tl-row"><h3>{l("assemblyStructure")} ({children.length})</h3>{canCreate&&data.effective_active&&!target&&<button className="tl-primary" type="button" onClick={()=>start(rootNode)}><Plus size={15}/>{l("addComponent")}</button>}</div>
    {!treeLoading&&!treeError&&children.length>0&&<div className="tl-tree-toolbar"><label className="tl-search"><Search size={15}/><input value={componentSearch} onChange={e=>setComponentSearch(e.target.value)} placeholder={l("searchComponents")} aria-label={l("searchComponents")}/></label><select aria-label={l("status")} value={componentStatus} onChange={e=>setComponentStatus(e.target.value)}><option value="">{l("allStatuses")}</option><option value="active">{l("active")}</option><option value="inactive">{l("inactive")}</option><option value="blocked">{l("blocked")}</option></select><div className="tl-tree-toolbar-actions"><button type="button" disabled={filtering} onClick={expandAll}><ChevronDown size={14}/>{l("expandAll")}</button><button type="button" disabled={filtering} onClick={collapseAll}><ChevronRight size={14}/>{l("collapseAll")}</button>{filtering&&<button type="button" onClick={()=>{setComponentSearch("");setComponentStatus("");}}><X size={14}/>{l("clearFilters")}</button>}</div>{filtering&&<small role="status">{l("matchingComponents")} {matching.length}/{children.length}</small>}</div>}
    {treeLoading?<small>{l("loading")}</small>:treeError?<p className="tl-error">{l("error")} <button type="button" onClick={()=>setTreeRefresh(n=>n+1)}>{l("retry")}</button></p>:<div className="tl-table-scroll"><table className="tl-assembly-tree"><thead><tr><th>{l("assemblyStructure")}</th><th>{l("name")}</th><th>{l("quantity")}</th><th>{l("revision")}</th><th>{l("status")}</th><th></th></tr></thead><tbody>{visible.map(({node,depth})=>{const hasChildren=(byParent.get(node.id)||[]).length>0;const isExpanded=filtering||(expanded[node.id]??depth===0);return <tr key={node.id} className={depth===0?"tl-tree-root":filtering&&!matchingIds.has(node.id)?"tl-tree-context":""}><td><div className="tl-tree-identity" style={{paddingLeft:depth*20}}>{hasChildren?<button type="button" className="tl-icon tl-tree-toggle" disabled={filtering} aria-expanded={isExpanded} aria-label={l(isExpanded?"collapseBranch":"expandBranch")+" "+node.code} onClick={()=>setExpanded(old=>({...old,[node.id]:!isExpanded}))}>{isExpanded?<ChevronDown size={15}/>:<ChevronRight size={15}/>}</button>:<span className="tl-tree-spacer"/>}<Box size={15}/><strong>{node.code}</strong></div></td><td>{node.name}</td><td>{depth===0?"—":node.quantity}</td><td>{node.current_revision?.label||"—"}</td><td><HierarchyStatus node={node}/></td><td><div className="tl-tree-actions"><button type="button" className="tl-icon" aria-busy={downloading===node.id} disabled={!node.effective_active||!node.has_design_files||downloading!==null} aria-label={l("downloadIndividual")+" "+node.code} title={l(node.has_design_files?"downloadIndividual":"noDesignFiles")} onClick={()=>void downloadNode(node)}>{downloading===node.id?<small>…</small>:<Download size={15}/>}</button>{depth>0&&<button type="button" disabled={!!target} onClick={()=>navigate("/tooling/"+node.id)}>{l("open")}</button>}{canCreate&&node.effective_active&&<button type="button" disabled={!!target} onClick={()=>start(node)}><Plus size={14}/>{l("addChildShort")}</button>}</div></td></tr>;})}</tbody></table>{children.length===0&&<small>{l("noComponents")}</small>}{filtering&&!matching.length&&<p className="tl-tree-empty">{l("noMatchingComponents")}</p>}</div>}
    {error&&<p className="tl-error" role="alert">{error}</p>}{target&&<form className="tl-form" onSubmit={submit}><div className="tl-preview"><small>{l("addingTo")}: {target.code}</small><strong>{preview||"—"}</strong><small>{l("inheritedApplications")}</small></div><fieldset className="tl-fieldset" disabled={busy||registered!==null}><div className="tl-grid2"><label>{l("name")}<input required maxLength={255} value={name} onChange={e=>setName(e.target.value)}/></label><label>{l("quantity")}<input required type="number" min={1} max={2147483647} step={1} value={quantity} onChange={e=>setQuantity(e.target.value)}/></label></div><label>{l("description")}<textarea required rows={3} value={description} onChange={e=>setDescription(e.target.value)}/></label><label className="tl-inline-check"><input type="checkbox" checked={grouping} onChange={e=>setGrouping(e.target.checked)}/>{l("grouping")}</label>
    <DesignPicker add={add} disabled={busy}/>{uploads.map((u,i)=><div className="tl-file" key={i}>{u.path}<button type="button" onClick={()=>setUploads(old=>old.filter((_,j)=>j!==i))}><X size={14}/></button></div>)}</fieldset>
    <fieldset disabled={busy} className="tl-fieldset"><SelectedImages images={images} change={setImages}/></fieldset><div className="tl-row tl-end"><button type="button" disabled={busy} onClick={()=>{if(registered!==null){setExpanded(old=>({...old,[target.id]:true}));setTreeRefresh(n=>n+1);onCreated();}reset();}}>{l(registered!==null?"continueWithoutImages":"cancel")}</button><button className="tl-primary" disabled={busy||(!preview&&registered===null)}>{l(registered!==null?"savePendingImages":"save")}</button></div></form>}
  </section>;
}

function Detail({id,close}:{id:number;close:()=>void}) {
  const {t}=useTranslation();const l=(k:string)=>t("tooling."+k);const navigate=useNavigate();const [exporting,setExporting]=useState(false);
  const [data,setData]=useState<FixtureDetail|null>(null);const [error,setError]=useState("");const [pendingImages,setPendingImages]=useState<File[]>([]);const [busy,setBusy]=useState(false);const canEdit=useAuthStore(s=>s.hasPermission("tooling","edit"));const [reload,setReload]=useState(0);const [activityRefresh,setActivityRefresh]=useState(0);const [viewer,setViewer]=useState<number|null>(null);const [confirm,setConfirm]=useState<{kind:"activation";active:boolean}|{kind:"image";id:number;name:string}|null>(null);
  useEffect(()=>{let live=true;toolingApi.detail(id).then(r=>{if(live)setData(r);}).catch(()=>{if(live)setError(l("error"));});return()=>{live=false;};},[id,reload]);
  async function confirmChange(){if(!confirm||busy)return;setBusy(true);setError("");try{if(confirm.kind==="activation")await toolingApi.activation(id,confirm.active);else await toolingApi.removeImage(id,confirm.id);setConfirm(null);setReload(n=>n+1);setActivityRefresh(n=>n+1);}catch{setConfirm(null);setError(l("error"));}finally{setBusy(false);}}
  return <div className="tl-page tl-detail"><div className="tl-detail-navigation"><button className="tl-back" onClick={()=>data?.parent?navigate("/tooling/"+data.parent):close()}><ArrowLeft size={15}/>{l("back")}</button>{data&&<nav aria-label={l("assemblyPath")} className="tl-breadcrumbs"><button type="button" onClick={close}>{l("title")}</button>{(data.breadcrumbs||[]).map(node=><span key={node.id}><ChevronRight size={13}/>{node.id===id?<strong aria-current="page">{node.code}</strong>:<button type="button" title={node.name} onClick={()=>navigate("/tooling/"+node.id)}>{node.code}</button>}</span>)}</nav>}</div>
    {error&&<p className="tl-error" role="alert">{error}</p>}{!data&&!error&&<p>{l("loading")}</p>}{data&&<>
    <header className="tl-card tl-detail-header">
      <div className="tl-row tl-wrap"><div className="tl-detail-title"><h1>{data.code}</h1><HierarchyStatus node={data}/><span className="tl-rev-chip">{data.current_revision?.label||"—"}</span></div>
      <div className="tl-row tl-wrap"><button disabled={!data.effective_active||exporting||!data.current_revision} onClick={async()=>{setExporting(true);setError("");try{await toolingApi.downloadAssembly(id,data.code+"_assembly.zip");setActivityRefresh(n=>n+1);}catch{setError(l("assemblyDownloadError"));}finally{setExporting(false);}}}><Download size={15}/>{l(exporting?"loading":"downloadAssembly")}</button>{data.revisions[0]?.files.length>0&&data.current_revision?.id&&<button disabled={!data.effective_active} onClick={()=>toolingApi.download(id,data.current_revision!.id,data.code+"_"+data.current_revision!.label+".zip").then(()=>setActivityRefresh(n=>n+1)).catch(()=>setError(l("error")))}><Download size={15}/>{l("zip")}</button>}{canEdit&&<button disabled={busy||!!data.blocked_by} onClick={()=>setConfirm({kind:"activation",active:!data.is_active})}><Power size={15}/>{l(data.is_active?"deactivate":"reactivate")}</button>}{data.effective_active&&canEdit&&<button disabled={busy} onClick={()=>navigate("/tooling/"+id+"/edit")}><Pencil size={15}/>{l("editFixture")}</button>}{data.effective_active&&canEdit&&<button className="tl-primary" onClick={()=>navigate("/tooling/"+id+"/revisions/new")}><GitBranch size={15}/>{l("newRevision")}</button>}</div></div>
      <div className="tl-detail-info"><strong>{data.name}</strong><span>{data.description}</span>{data.parent&&<small>{data.parent_code} · {l("quantity")}: {data.quantity} · {l("totalQuantity")}: {data.accumulated_quantity}</small>}<small>{l("createdBy")}: {data.created_by_name} · {l("updated")}: {fmt(data.updated_at)}</small></div>
      <div className="tl-app-strip">{data.applications.map(a=><div className="tl-app-mini" key={a.id}><strong>{a.all_clients?l("allClients"):a.customer_name}</strong><span>{l("pn")}: {a.part_numbers.map(p=>p.ssiPN).join(", ")||l("noPn")}</span>{a.station&&<span>{l("station")}: {a.station}</span>}{a.equipment_code&&<span>{l("equipment")}: {a.equipment_code}</span>}</div>)}</div>
      {!data.effective_active&&<p className="tl-error">{data.blocked_by?t("tooling.blockedBy",{code:data.blocked_by.code}):l("readOnly")}{data.blocked_by&&<> · <button type="button" onClick={()=>navigate("/tooling/"+data.blocked_by!.id)}>{l("open")}</button></>}</p>}
    </header>
    <ComponentPanel data={data} onDownloaded={()=>setActivityRefresh(n=>n+1)} onCreated={()=>{setReload(n=>n+1);setActivityRefresh(n=>n+1);}}/>
    <details className="tl-card tl-disclosure"><summary><Images size={17}/><strong>{l("gallery")}</strong><small>{data.images.length} {l("images")}</small><ChevronDown className="tl-disclosure-chevron" size={17}/></summary><div className="tl-disclosure-body">
    {data.effective_active&&canEdit&&<div className="tl-gallery-controls"><SelectedImages images={pendingImages} change={setPendingImages}/><button className="tl-primary" disabled={busy||!pendingImages.length} onClick={async()=>{setBusy(true);setError("");try{await toolingApi.uploadImages(id,pendingImages);setPendingImages([]);setReload(n=>n+1);setActivityRefresh(n=>n+1);}catch{setError(l("error"));}finally{setBusy(false);}}}>{l("uploadImages")}</button></div>}
    <div className="tl-gallery">{data.images.map((a,i)=><div key={a.id} className="tl-gallery-item"><GalleryImage fixture={id} image={a.id} name={a.original_name} onExpand={()=>setViewer(i)}/>{data.effective_active&&canEdit&&<button className="tl-image-remove" disabled={busy} title={l("removeImage")} aria-label={l("removeImage")+" "+a.original_name} onClick={()=>setConfirm({kind:"image",id:a.id,name:a.original_name})}><Trash2 size={14}/></button>}</div>)}</div>{!data.images.length&&<small>{l("noImages")}</small>}</div></details>
    <section className="tl-card tl-revision-list"><div className="tl-row"><h3>{l("history")}</h3><small>{data.revisions.length}</small></div>{data.revisions.map(r=><details key={r.id} className="tl-revision-entry" open={r.number===data.current_revision?.number?true:undefined}><summary><strong>{r.label}</strong>{r.number===data.current_revision?.number&&<span className="tl-rev-chip">{l("current")}</span>}<small>{r.created_by_name} · {fmt(r.created_at)}</small><ChevronDown size={15}/></summary><div className="tl-revision-content"><div className="tl-row"><p>{r.reason}</p><button disabled={!data.effective_active||!r.files.length} onClick={()=>toolingApi.download(id,r.id,data.code+"_"+r.label+".zip").then(()=>setActivityRefresh(n=>n+1)).catch(()=>setError(l("error")))}><Download size={14}/>{l("zip")}</button></div>{r.files.map(f=><div className="tl-file" key={f.id}><span>{f.relative_path}</span><button className="tl-icon" aria-label={l("download")+" "+f.relative_path} disabled={!data.effective_active} onClick={()=>toolingApi.download(id,r.id,f.relative_path.split("/").pop()||f.relative_path,f.id).then(()=>setActivityRefresh(n=>n+1)).catch(()=>setError(l("error")))}><Download size={15}/></button></div>)}</div></details>)}</section>
    <ActivityHistory id={id} refresh={activityRefresh}/>{viewer!==null&&data.images[viewer]&&<ImageViewer fixture={id} images={data.images} initial={viewer} close={()=>setViewer(null)}/>}
    {confirm&&<ConfirmAction busy={busy} message={confirm.kind==="activation"?l(confirm.active?"confirmReactivate":"confirmDeactivate"):t("tooling.confirmRemoveImage",{name:confirm.name})} confirmLabel={l(confirm.kind==="activation"?(confirm.active?"reactivate":"deactivate"):"removeImage")} onConfirm={confirmChange} onClose={()=>setConfirm(null)}/>}
    </>}
  </div>;
}

export function ToolingEditPage(){
  const {id}=useParams();const fixtureId=Number(id);const navigate=useNavigate();const {t}=useTranslation();const l=(k:string)=>t("tooling."+k);
  const [data,setData]=useState<FixtureDetail|null>(null);const [units,setUnits]=useState<BU[]>([]);const [name,setName]=useState("");const [description,setDescription]=useState("");const [apps,setApps]=useState<ApplicationInput[]>([]);const [quantity,setQuantity]=useState("1");const [error,setError]=useState("");const [busy,setBusy]=useState(false);const [retry,setRetry]=useState(0);
  useEffect(()=>{let live=true;setError("");Promise.all([toolingApi.detail(fixtureId),toolingApi.units()]).then(([fixture,catalog])=>{if(!live)return;setData(fixture);setUnits(catalog);setName(fixture.name);setDescription(fixture.description);setQuantity(String(fixture.quantity));setApps(fixture.applications.map(a=>({bu_id:a.all_clients?null:Number(a.customer_key),all_clients:a.all_clients,pn_ids:a.part_numbers.map(p=>p.pn_id),station:a.station,equipment_code:a.equipment_code})));}).catch(()=>{if(live)setError(l("error"));});return()=>{live=false;};},[fixtureId,retry]);
  const back=()=>navigate("/tooling/"+fixtureId);
  async function submit(e:React.FormEvent){e.preventDefault();if(busy||!data?.effective_active)return;setError("");if(!name.trim()||!description.trim()||(!data.parent&&(!apps.length||apps.some(a=>!a.all_clients&&!a.bu_id)))){setError(l("required"));return;}setBusy(true);try{await toolingApi.update(fixtureId,{name:name.trim(),description:description.trim(),...(data.parent?{quantity:Number(quantity)}:{applications:apps})});navigate("/tooling/"+fixtureId,{replace:true,state:{notice:l("fixtureUpdated")}});}catch{setError(l("error"));}finally{setBusy(false);}}
  return <PageFrame title={l("editFixture")} close={()=>{if(!busy)back();}} backLabel={l("backDetail")}>{error&&<p role="alert" className="tl-error">{error} {!data&&<button onClick={()=>setRetry(n=>n+1)}>{l("retry")}</button>}</p>}{!data&&!error&&<p>{l("loading")}</p>}{data&&!data.effective_active&&<p className="tl-error">{l("readOnly")}</p>}{data?.effective_active&&<form className="tl-form" onSubmit={submit}><fieldset className="tl-fieldset" disabled={busy}><div className="tl-preview"><strong>{data.code} · {data.current_revision?.label||"—"}</strong><small>{l("metadataHint")}</small></div>
    <label>{l("name")} *<input required maxLength={255} value={name} onChange={e=>setName(e.target.value)}/></label><label>{l("description")} *<textarea required rows={3} value={description} onChange={e=>setDescription(e.target.value)}/></label>
    {data.parent?<><label>{l("quantity")}<input required type="number" min={1} max={2147483647} step={1} value={quantity} onChange={e=>setQuantity(e.target.value)}/></label><small>{l("inheritedApplications")}</small></>:<><div className="tl-row"><h3>{l("applications")}</h3><button type="button" onClick={()=>setApps(a=>[...a,blank()])}><Plus size={15}/>{l("addApplication")}</button></div>
    {apps.map((a,i)=><ApplicationFields key={i} value={a} units={units} change={v=>setApps(old=>old.map((x,j)=>j===i?v:x))} remove={apps.length>1?()=>setApps(old=>old.filter((_,j)=>i!==j)):undefined}/>)}
    </>}
    </fieldset><footer className="tl-row tl-end"><button type="button" disabled={busy} onClick={back}>{l("cancel")}</button><button className="tl-primary" disabled={busy}>{busy?l("loading"):l("saveChanges")}</button></footer></form>}</PageFrame>;
}

export function ToolingRevisionPage(){
  const {id}=useParams();const fixtureId=Number(id);const navigate=useNavigate();const {t}=useTranslation();const l=(k:string)=>t("tooling."+k);
  const [data,setData]=useState<FixtureDetail|null>(null);const [reason,setReason]=useState("");const [uploads,setUploads]=useState<Upload[]>([]);const [excluded,setExcluded]=useState<string[]>([]);const [error,setError]=useState("");const [busy,setBusy]=useState(false);
  useEffect(()=>{let live=true;toolingApi.detail(fixtureId).then(r=>{if(live)setData(r);}).catch(()=>{if(live)setError(l("error"));});return()=>{live=false;};},[fixtureId]);
  const previous=data?.revisions.find(r=>r.number===data.current_revision?.number);
  const key=(path:string)=>path.toLowerCase();
  const replacement=(path:string)=>uploads.some(u=>key(u.path)===key(path));
  function add(files:File[]){if(!files.length)return;const next=Array.from(files).map(file=>({file,path:file.webkitRelativePath?file.webkitRelativePath.split("/").slice(1).join("/"):file.name}));setUploads(old=>{const map=new Map(old.map(u=>[key(u.path),u]));next.forEach(u=>map.set(key(u.path),u));return Array.from(map.values());});setExcluded(old=>old.filter(path=>!next.some(u=>key(u.path)===key(path))));}
  async function submit(e:React.FormEvent){e.preventDefault();if(!data||!previous||!data.effective_active||busy)return;setError("");if(!reason.trim()||(!uploads.length&&!excluded.length)){setError(l("revisionRequired"));return;}if(!uploads.length&&excluded.length===previous.files.length){setError(l("oneFileRequired"));return;}setBusy(true);try{await toolingApi.createRevision(fixtureId,{reason:reason.trim(),base_revision:previous.number,exclude_paths:excluded},uploads);navigate("/tooling/"+fixtureId,{replace:true,state:{notice:l("revisionSaved")}});}catch{setError(l("revisionError"));}finally{setBusy(false);}}
  return <PageFrame title={l("newRevision")} close={()=>{if(!busy)navigate("/tooling/"+fixtureId);}}>{error&&<p role="alert" className="tl-error">{error}</p>}{!data&&!error&&<p>{l("loading")}</p>}{data&&!data.effective_active&&<p className="tl-error">{l("readOnly")}</p>}{data?.effective_active&&previous&&<form className="tl-form" onSubmit={submit}><fieldset className="tl-fieldset" disabled={busy}>
    <div className="tl-preview"><strong>{data.code} · {data.name}</strong><small>{l("current")}: {previous.label} → {l("revision")} {previous.number+1}</small></div>
    <label>{l("reason")} *<textarea required rows={3} value={reason} onChange={e=>setReason(e.target.value)}/></label>
    <div><h3>{l("inheritedFiles")}</h3><small>{l("inheritHint")}</small></div>
    <div className="tl-revision-content">{previous.files.map(file=><div className="tl-file" key={file.id}><span>{file.relative_path}</span>{replacement(file.relative_path)?<span className="tl-rev-chip">{l("replaced")}</span>:<label className="tl-inline-check"><input type="checkbox" checked={!excluded.includes(file.relative_path)} onChange={e=>setExcluded(old=>e.target.checked?old.filter(path=>path!==file.relative_path):[...old,file.relative_path])}/>{l(excluded.includes(file.relative_path)?"excluded":"keep")}</label>}</div>)}</div>
    <div><h3>{l("newFiles")}</h3><small>{l("replaceHint")}</small></div>
    <DesignPicker add={add} disabled={busy}/>
    {uploads.map(u=><div className="tl-file" key={key(u.path)}><span>{u.path}</span><span className="tl-rev-chip">{l(previous.files.some(f=>key(f.relative_path)===key(u.path))?"replaced":"added")}</span><button type="button" className="tl-icon" aria-label={l("remove")} onClick={()=>setUploads(old=>old.filter(f=>key(f.path)!==key(u.path)))}><X size={15}/></button></div>)}
    </fieldset><footer className="tl-row tl-end"><button type="button" disabled={busy} onClick={()=>navigate("/tooling/"+fixtureId)}>{l("cancel")}</button><button className="tl-primary" disabled={busy}>{busy?l("loading"):l("saveRevision")}</button></footer></form>}</PageFrame>;
}

export default function ToolingPage(){
  const {t}=useTranslation();const l=(k:string)=>t("tooling."+k);const canCreate=useAuthStore(s=>s.hasPermission("tooling","create"));const navigate=useNavigate();const location=useLocation();
  const [units,setUnits]=useState<BU[]>([]);const [summary,setSummary]=useState<Summary|null>(null);const [rows,setRows]=useState<Fixture[]>([]);
  const [search,setSearch]=useState("");const [status,setStatus]=useState("");const [bu,setBu]=useState("");const [page,setPage]=useState(1);const [count,setCount]=useState(0);const [hasNext,setHasNext]=useState(false);
  const [loading,setLoading]=useState(true);const [error,setError]=useState(false);const [catalogError,setCatalogError]=useState(false);const [refresh,setRefresh]=useState(0);const notice=typeof location.state?.notice==="string"?location.state.notice:"";
  useEffect(()=>{let live=true;setCatalogError(false);toolingApi.units().then(r=>{if(live)setUnits(r);}).catch(()=>{if(live)setCatalogError(true);});toolingApi.summary().then(r=>{if(live)setSummary(r);}).catch(()=>{if(live)setSummary(null);});return()=>{live=false;};},[refresh]);
  useEffect(()=>{let live=true;setLoading(true);setError(false);const timer=window.setTimeout(()=>{toolingApi.list({search,status,bu_id:bu,page}).then(r=>{if(live){setRows(r.results);setCount(r.count);setHasNext(!!r.next);}}).catch(()=>{if(live)setError(true);}).finally(()=>{if(live)setLoading(false);});},200);return()=>{live=false;window.clearTimeout(timer);};},[search,status,bu,page,refresh]);
  return <div className="tl-page"><header className="tl-row tl-wrap"><div><h1>{l("title")}</h1><p>{l("subtitle")}</p></div>{canCreate&&<button className="tl-primary" onClick={()=>navigate("/tooling/new")}><Plus size={18}/>{l("new")}</button>}</header>
    <div className="tl-kpis">{(["total","active","inactive"] as const).map(k=><div className="tl-card" key={k}><small>{l(k)}</small><strong>{summary?.[k]??"—"}</strong></div>)}</div>
    {notice&&<p role="status" className="tl-notice">{notice}</p>}{catalogError&&<p className="tl-error">{l("catalogError")} <button onClick={()=>setRefresh(n=>n+1)}>{l("retry")}</button></p>}
    <section className="tl-card"><div className="tl-filters"><label className="tl-search"><Search size={17}/><input placeholder={l("search")} aria-label={l("search")} value={search} onChange={e=>{setSearch(e.target.value);setPage(1);}}/></label><select aria-label={l("customer")} value={bu} onChange={e=>{setBu(e.target.value);setPage(1);}}><option value="">{l("allClients")}</option><option value="all">{l("allClients")} · {l("applications")}</option>{units.map(u=><option key={u.bu_id} value={u.bu_id}>{u.bu_name}</option>)}</select><select aria-label={l("status")} value={status} onChange={e=>{setStatus(e.target.value);setPage(1);}}><option value="">{l("allStatuses")}</option><option value="active">{l("active")}</option><option value="inactive">{l("inactive")}</option></select></div>
    {loading?<p>{l("loading")}</p>:error?<p className="tl-error">{l("error")} <button onClick={()=>setRefresh(n=>n+1)}>{l("retry")}</button></p>:!rows.length?<div className="tl-empty"><Box size={32}/><p>{l("empty")}</p></div>:<div className="tl-fixture-grid">{rows.map(r=><FixtureCard key={r.id} fixture={r} onOpen={()=>navigate("/tooling/"+r.id)}/>)}</div>}

    <footer className="tl-row"><small>{count} {l("count")}</small><div className="tl-row"><button disabled={page===1||loading} onClick={()=>setPage(p=>p-1)}>{l("previous")}</button><span>{l("page")} {page}</span><button disabled={!hasNext||loading} onClick={()=>setPage(p=>p+1)}>{l("next")}</button></div></footer></section>

  </div>;
}

export function ToolingCreatePage(){
  const navigate=useNavigate();const {t}=useTranslation();const [units,setUnits]=useState<BU[]>([]);const [error,setError]=useState(false);
  useEffect(()=>{let live=true;toolingApi.units().then(r=>{if(live)setUnits(r);}).catch(()=>{if(live)setError(true);});return()=>{live=false;};},[]);
  return <>{error&&<p role="alert">{t("tooling.catalogError")}</p>}<CreateForm units={units} close={()=>navigate("/tooling")} done={(id,notice)=>navigate("/tooling/"+id,{replace:true,state:{notice}})}/></>;
}
export function ToolingDetailPage(){
  const {id}=useParams();const navigate=useNavigate();const location=useLocation();
  return <>{typeof location.state?.notice==="string"&&<p className="tl-notice" role="status">{location.state.notice}</p>}<Detail key={id} id={Number(id)} close={()=>navigate("/tooling")}/></>;
}
