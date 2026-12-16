import apiClient from "../../services/api.client";

const base = "/tooling";

// Django uses RFC 6266 filename or UTF-8 filename* for attachments.
function attachmentName(header: unknown, fallback: string): string {
  if (typeof header !== "string") return fallback;
  const encoded = header.match(/filename\*\s*=\s*UTF-8''([^;]+)/i);
  let name = "";
  if (encoded) {
    try { name = decodeURIComponent(encoded[1].trim()); } catch { /* use plain filename */ }
  }
  if (!name) {
    const plain = header.match(/filename\s*=\s*(?:"((?:\\.|[^"])*)"|([^;]+))/i);
    if (plain) name = (plain[1] ?? plain[2]).trim().replace(/\\(.)/g, "$1");
  }
  return name && !/[\/\\\u0000-\u001f]/.test(name) ? name : fallback;
}
export interface BU { bu_id: number; bu_name: string }
export interface PN { pn_id: number; ssiPN: string; bu_id: number }
export interface Application { id: number; customer_key: string; customer_name: string; all_clients: boolean; part_numbers: {pn_id: number; ssiPN: string}[]; station: string; equipment_code: string }
export interface ApplicationInput { bu_id: number | null; all_clients: boolean; pn_ids: number[]; station: string; equipment_code: string }
export interface Fixture { id: number; parent:number|null;parent_code:string|null;quantity:number;effective_active:boolean;blocked_by:{id:number;code:string}|null; code: string; name: string; description: string; is_active: boolean; created_by_name: string; updated_at: string; applications: Application[]; images: RefImage[]; current_revision: {id: number; number: number; label: string} | null }
export interface DesignFile {id: number; relative_path: string; size_bytes: number; sha256: string}
export interface Revision {id: number; number: number; label: string; reason: string; created_by_name: string; created_at: string; files: DesignFile[]}
export interface RefImage {id: number; original_name: string}
export type AssemblyNode = Pick<Fixture,"id"|"parent"|"code"|"name"|"description"|"quantity"|"is_active"|"effective_active"|"blocked_by"|"current_revision"> & {has_design_files:boolean};
export interface FixtureDetail extends Fixture {revisions: Revision[];accumulated_quantity:string;breadcrumbs:{id:number;code:string;name:string}[]}
export interface Page<T> {count: number; next: string | null; previous: string | null; results: T[]}
export interface Summary {total: number; active: number; inactive: number}
export interface Upload {file: File; path: string}
export interface ActivityEvent {id:number; action:string; actor_name:string; details:Record<string,unknown>; created_at:string}
export interface ToolingSettings {code_template:string;revision_template:string;design_root:string;image_root:string;next_sequence:string;updated_at:string}
export type SettingsInput = Pick<ToolingSettings,"code_template"|"revision_template"|"design_root"|"image_root">;
export interface StorageCheck {configured:boolean;readable:boolean;writable:boolean;status:"ok"|"unconfigured"|"inaccessible"|"write_failed"}
export type NetworkStorageCheck = StorageCheck & {path:string};
export interface ToolingArea {id:number;qwall_bu_id:number|null;name:string;prefix:string;is_active:boolean;last_value:number}
export interface NamingConfig {naming_mode:"global"|"area"|"combined";area_template:string;combined_template:string;child_digits:number;code_template:string;revision_template:string}
export type AreaInput = Pick<ToolingArea,"qwall_bu_id"|"prefix"|"is_active">;
export const toolingApi = {
  assemblyTree: (id:number) => apiClient.get<AssemblyNode[]>(`${base}/fixtures/${id}/components/`,{params:{tree:1}}).then(r=>r.data),
  components: (id:number) => apiClient.get<Fixture[]>(`${base}/fixtures/${id}/components/`).then(r=>r.data),
  componentPreview: (id:number) => apiClient.get<{code:string;full_name:string}>(`${base}/fixtures/${id}/components/preview/`).then(r=>r.data),
  createComponent: (id:number, metadata:{name:string;description:string;quantity:number;grouping:boolean}, uploads:Upload[]) => {
    const form=new FormData();form.append("metadata",JSON.stringify(metadata));
    uploads.forEach(({file,path})=>{form.append("files",file);form.append("paths",path);});
    return apiClient.post<{id:number;code:string}>(`${base}/fixtures/${id}/components/create/`,form,{headers:{"Content-Type":"multipart/form-data"}}).then(r=>r.data);
  },
  areaSource: () => apiClient.get<{data:BU[]}>(`${base}/settings/areas/source/`).then(r=>r.data.data),
  areas: () => apiClient.get<{naming_mode:NamingConfig["naming_mode"];areas:ToolingArea[]}>(`${base}/catalog/areas/`).then(r=>r.data),
  adminAreas: () => apiClient.get<ToolingArea[]>(`${base}/settings/areas/`).then(r=>r.data),
  saveArea: (data:AreaInput,id?:number) => (id===undefined?apiClient.post<ToolingArea>(`${base}/settings/areas/`,data):apiClient.patch<ToolingArea>(`${base}/settings/areas/${id}/`,data)).then(r=>r.data),
  namingConfig: () => apiClient.get<NamingConfig>(`${base}/settings/naming/`).then(r=>r.data),
  saveNaming: (data:NamingConfig) => apiClient.patch<NamingConfig>(`${base}/settings/naming/`,data).then(r=>r.data),
  namingPreview: (data:NamingConfig,area_id:number|null) => apiClient.post<{code:string;child:string;nested:string;full_name:string;next_sequence:string}>(`${base}/settings/naming/preview/`,{...data,area_id}).then(r=>r.data),
  networkTest: () => apiClient.post<{design:NetworkStorageCheck;images:NetworkStorageCheck}>(`${base}/settings/network-test/`,{}).then(r=>r.data),
  settings: () => apiClient.get<ToolingSettings>(`${base}/settings/`).then(r=>r.data),
  saveSettings: (data:Partial<SettingsInput>) => apiClient.patch<ToolingSettings>(`${base}/settings/`,data).then(r=>r.data),
  settingsPreview: (data:Pick<SettingsInput,"code_template"|"revision_template">) => apiClient.post<{full_name:string;next_sequence:string}>(`${base}/settings/preview/`,data).then(r=>r.data),
  storageTest: (data:Pick<SettingsInput,"design_root"|"image_root">) => apiClient.post<{design:StorageCheck;images:StorageCheck}>(`${base}/settings/storage-test/`,data).then(r=>r.data),
  update: (id:number, data:{name:string;description:string;applications?:ApplicationInput[];quantity?:number}) => apiClient.put(`${base}/fixtures/${id}/edit/`,data).then(r=>r.data),
  activation: (id:number,is_active:boolean) => apiClient.post(`${base}/fixtures/${id}/activation/`,{is_active}).then(r=>r.data),
  removeImage: (id:number,image:number) => apiClient.post(`${base}/fixtures/${id}/images/${image}/remove/`,{}).then(r=>r.data),
  activity: (id:number,page:number) => apiClient.get<Page<ActivityEvent>>(`${base}/fixtures/${id}/activity/`,{params:{page}}).then(r=>r.data),
  list: (params: Record<string, string | number>) => apiClient.get<Page<Fixture>>(`${base}/fixtures/`, {params}).then(r=>r.data),
  summary: () => apiClient.get<Summary>(`${base}/summary/`).then(r=>r.data),
  units: () => apiClient.get<{data: BU[]}>(`${base}/catalog/business-units/`).then(r=>r.data.data),
  parts: (bu_id: number) => apiClient.get<{data: PN[]}>(`${base}/catalog/part-numbers/`, {params:{bu_id}}).then(r=>r.data.data),
  preview: (area_id?:number) => apiClient.get<{code:string; revision:string; full_name:string}>(`${base}/naming-preview/`,{params:{area_id}}).then(r=>r.data),
  detail: (id:number) => apiClient.get<FixtureDetail>(`${base}/fixtures/${id}/`).then(r=>r.data),
  create: (metadata:{name:string;description:string;applications:ApplicationInput[];area_id?:number;grouping?:boolean}, uploads:Upload[]) => {
    const form = new FormData();
    form.append("metadata", JSON.stringify(metadata));
    uploads.forEach(({file,path})=>{form.append("files",file);form.append("paths",path);});
    return apiClient.post<{id:number;code:string}>(`${base}/fixtures/create/`,form,{headers:{"Content-Type":"multipart/form-data"}}).then(r=>r.data);
  },
  createRevision: (id:number, metadata:{reason:string;base_revision:number;exclude_paths:string[]}, uploads:Upload[]) => {
    const form=new FormData();form.append("metadata",JSON.stringify(metadata));
    uploads.forEach(({file,path})=>{form.append("files",file);form.append("paths",path);});
    return apiClient.post<Revision>(`${base}/fixtures/${id}/revisions/`,form,{headers:{"Content-Type":"multipart/form-data"}}).then(r=>r.data);
  },
  uploadImages: (id:number, images:File[]) => {
    const form=new FormData();images.forEach(file=>form.append("images",file));
    return apiClient.post(`${base}/fixtures/${id}/images/`,form,{headers:{"Content-Type":"multipart/form-data"}});
  },
  image: (id:number,image:number) => apiClient.get<Blob>(`${base}/fixtures/${id}/images/${image}/content/`,{responseType:"blob"}).then(r=>r.data),
  downloadAssembly: async (id:number, filename:string) => {
    const response=await apiClient.get<Blob>(`${base}/fixtures/${id}/assembly/download/`,{responseType:"blob",timeout:300000});
    const url=URL.createObjectURL(response.data);
    const a=document.createElement("a");a.href=url;a.download=attachmentName(response.headers["content-disposition"],filename);a.click();window.setTimeout(()=>URL.revokeObjectURL(url),1000);
  },
  download: async (id:number, revision:number, filename:string, file?:number) => {
    const path=`${base}/fixtures/${id}/revisions/${revision}/`+(file===undefined?"download/":`files/${file}/download/`);
    const response=await apiClient.get<Blob>(path,{responseType:"blob"});
    const url=URL.createObjectURL(response.data);
    const a=document.createElement("a");a.href=url;a.download=attachmentName(response.headers["content-disposition"],filename);a.click();window.setTimeout(()=>URL.revokeObjectURL(url),1000);
  },
};
