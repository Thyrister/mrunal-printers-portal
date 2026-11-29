import api from './client';
import type { Supplier, PaginatedResponse } from '../types';

export const suppliersApi = {
  list: (params: { page?: number; page_size?: number; search?: string; material_id?: number }) =>
    api.get<PaginatedResponse<Supplier>>('/suppliers', { params }).then((r) => r.data),
  get: (id: number) => api.get<Supplier>(`/suppliers/${id}`).then((r) => r.data),
  create: (data: Partial<Supplier> & { material_ids?: number[] }) =>
    api.post<Supplier>('/suppliers', data).then((r) => r.data),
  update: (id: number, data: Partial<Supplier> & { material_ids?: number[] }) =>
    api.put<Supplier>(`/suppliers/${id}`, data).then((r) => r.data),
  delete: (id: number) => api.delete(`/suppliers/${id}`),
};
