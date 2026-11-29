import flowApi from './api';
import type {
  AlternativesResponse,
  FlowSummary,
  MaterialRequirement,
  PurchaseRequestRow,
  PurchaseRequestStatus,
  SalesEnquiry,
  SuggestionsResponse,
} from './types';

export interface EnquiryPayload {
  customer_name: string;
  company_name: string;
  job_name: string;
  size: string;
  quantity: number;
  contact_person?: string | null;
  phone?: string | null;
  email?: string | null;
  city?: string | null;
  paper_type?: string | null;
  gsm?: number | null;
  printing?: string | null;
  cards_per_sheet?: number | null;
  rate?: number | null;
  delivery_date?: string | null;
  notes?: string | null;
}

export const enquiriesApi = {
  list: (params: { status?: string; search?: string; ready_only?: boolean } = {}) =>
    flowApi.get<{ items: SalesEnquiry[]; total: number }>('/enquiries', { params }).then((r) => r.data),
  get: (id: number) => flowApi.get<SalesEnquiry>(`/enquiries/${id}`).then((r) => r.data),
  create: (data: EnquiryPayload) => flowApi.post<SalesEnquiry>('/enquiries', data).then((r) => r.data),
  update: (id: number, data: Partial<EnquiryPayload>) =>
    flowApi.put<SalesEnquiry>(`/enquiries/${id}`, data).then((r) => r.data),
  remove: (id: number) => flowApi.delete(`/enquiries/${id}`).then((r) => r.data),
  review: (id: number) => flowApi.post<SalesEnquiry>(`/enquiries/${id}/review`).then((r) => r.data),
  approve: (id: number, review_notes?: string) =>
    flowApi.post<SalesEnquiry>(`/enquiries/${id}/approve`, { review_notes }).then((r) => r.data),
  reject: (id: number, review_notes?: string) =>
    flowApi.post<SalesEnquiry>(`/enquiries/${id}/reject`, { review_notes }).then((r) => r.data),
  suggestMaterials: (id: number) =>
    flowApi.get<SuggestionsResponse>(`/enquiries/${id}/suggest-materials`).then((r) => r.data),
  addRequirement: (
    id: number,
    data: { material_id?: number | null; material_name: string; unit?: string | null; required_quantity: number },
  ) => flowApi.post<MaterialRequirement>(`/enquiries/${id}/requirements`, data).then((r) => r.data),
  createJob: (id: number) => flowApi.post<SalesEnquiry>(`/enquiries/${id}/create-job`).then((r) => r.data),
};

export const requirementsApi = {
  update: (id: number, data: { required_quantity?: number; material_id?: number | null; notes?: string | null }) =>
    flowApi.put<MaterialRequirement>(`/requirements/${id}`, data).then((r) => r.data),
  remove: (id: number) => flowApi.delete(`/requirements/${id}`).then((r) => r.data),
  alternatives: (id: number) =>
    flowApi.get<AlternativesResponse>(`/requirements/${id}/alternatives`).then((r) => r.data),
  substitute: (id: number, material_id: number) =>
    flowApi.post<MaterialRequirement>(`/requirements/${id}/substitute`, { material_id }).then((r) => r.data),
  raise: (id: number, data: { notes?: string; supplier_name?: string } = {}) =>
    flowApi.post<MaterialRequirement>(`/requirements/${id}/raise`, data).then((r) => r.data),
};

export const purchasingApi = {
  list: (params: { status?: string } = {}) =>
    flowApi.get<{ items: PurchaseRequestRow[]; total: number }>('/purchase-requests', { params }).then((r) => r.data),
  update: (
    id: number,
    data: { status: PurchaseRequestStatus; expected_date?: string | null; supplier_name?: string | null; notes?: string | null },
  ) => flowApi.put(`/purchase-requests/${id}`, data).then((r) => r.data),
};

export const flowSummaryApi = {
  get: () => flowApi.get<FlowSummary>('/summary').then((r) => r.data),
};

export interface FlowMaterial {
  id: number;
  name: string;
  unit: string | null;
  current_stock: number;
  low_stock_threshold: number;
}

export const flowMaterialsApi = {
  list: () => flowApi.get<FlowMaterial[]>('/materials').then((r) => r.data),
};
