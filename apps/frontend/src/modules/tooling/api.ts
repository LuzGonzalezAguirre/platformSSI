import apiClient from "../../services/api.client";

const base = "/tooling";
export interface BU { bu_id: number; bu_name: string }
export interface PN { pn_id: number; ssiPN: string; bu_id: number }
export interface Application { id: number; customer_key: string; customer_name: string; all_clients: boolean; part_numbers: {pn_id: number; ssiPN: string}[]; station: string; equipment_code: string }
export interface ApplicationInput { bu_id: number | null; all_clients: boolean; pn_ids: number[]; station: string; equipment_code: string }
export interface Fixture { id: number; code: string; name: string; description: string; is_active: boolean; created_by_name: string; updated_at: string; applications: Application[]; images: RefImage[]; current_revision: {id: number; number: number; label: string} | null }
export interface DesignFile {id: number; relative_path: string; size_bytes: number; sha256: string}
export interface Revision {id: number; number: number; label: string; reason: string; created_by_name: string; created_at: string; files: DesignFile[]}
export interface RefImage {id: number; original_name: string}
export interface FixtureDetail extends Fixture {revisions: Revision[]}
export interface Page<T> {count: number; next: string | null; previous: string | null; results: T[]}
export interface Summary {total: number; active: number; inactive: number}
export interface Upload {file: File; path: string}
export const toolingApi = {
  list: (params: Record<string, string | number>) => apiClient.get<Page<Fixture>>(`${base}/fixtures/`, {params}).then(r=>r.data),
  summary: () => apiClient.get<Summary>(`${base}/summary/`).then(r=>r.data),
  units: () => apiClient.get<{data: BU[]}>(`${base}/catalog/business-units/`).then(r=>r.data.data),
  parts: (bu_id: number) => apiClient.get<{data: PN[]}>(`${base}/catalog/part-numbers/`, {params:{bu_id}}).then(r=>r.data.data),
  preview: () => apiClient.get<{code:string; revision:string; full_name:string}>(`${base}/naming-preview/`).then(r=>r.data),
  detail: (id:number) => apiClient.get<FixtureDetail>(`${base}/fixtures/${id}/`).then(r=>r.data),
  create: (metadata:{name:string;description:string;applications:ApplicationInput[]}, uploads:Upload[]) => {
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
  download: async (id:number, revision:number, filename:string, file?:number) => {
    const path=`${base}/fixtures/${id}/revisions/${revision}/`+(file===undefined?"download/":`files/${file}/download/`);
    const response=await apiClient.get<Blob>(path,{responseType:"blob"});
    const url=URL.createObjectURL(response.data);
    const a=document.createElement("a");a.href=url;a.download=filename;a.click();window.setTimeout(()=>URL.revokeObjectURL(url),1000);
  },
};
