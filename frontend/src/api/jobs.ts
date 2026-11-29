import api from './client';
import type {
  PrintJob,
  PaginatedResponse,
  MaterialCalcResponse,
  JobUpdateLogEntry,
  StageSummary,
} from '../types';
import type { EditBase } from './editConflict';

export const jobsApi = {
  list: (params: { page?: number; page_size?: number; status?: string; stage?: string; search?: string; order_id?: number }) =>
    api.get<PaginatedResponse<PrintJob>>('/jobs', { params }).then((r) => r.data),
  stages: () => api.get<StageSummary>('/jobs/stages').then((r) => r.data),
  get: (id: number) => api.get<PrintJob>(`/jobs/${id}`).then((r) => r.data),
  create: (data: Partial<PrintJob>) => api.post<PrintJob>('/jobs', data).then((r) => r.data),
  update: (id: number, data: Partial<PrintJob>, base?: EditBase) =>
    api.put<PrintJob>(`/jobs/${id}`, base ? { ...data, base } : data).then((r) => r.data),
  updateStatus: (id: number, status: string) =>
    api.post<PrintJob>(`/jobs/${id}/status`, { status }).then((r) => r.data),
  downloadPdf: (id: number) =>
    api.get(`/jobs/${id}/pdf`, { responseType: 'blob' }).then((r) => r.data),
  calcMaterials: (data: {
    quantity: number;
    cards_per_sheet?: number;
    paper_gsm?: string | null;
    paper_type?: string | null;
    plate_quantity?: number;
  }) =>
    api
      .post<MaterialCalcResponse>('/jobs/calc-materials', data)
      .then((r) => r.data),
  listUpdateLogs: (id: number, params?: { section?: string; limit?: number }) =>
    api
      .get<JobUpdateLogEntry[]>(`/jobs/${id}/update-logs`, { params })
      .then((r) => r.data),
};
