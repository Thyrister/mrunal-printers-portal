import api from './client';
import type { Customer, PaginatedResponse } from '../types';

export const customersApi = {
  list: (params: { page?: number; page_size?: number; search?: string }) =>
    api.get<PaginatedResponse<Customer>>('/customers', { params }).then((r) => r.data),
  get: (id: number) => api.get<Customer>(`/customers/${id}`).then((r) => r.data),
  create: (data: Partial<Customer>) => api.post<Customer>('/customers', data).then((r) => r.data),
  update: (id: number, data: Partial<Customer>) =>
    api.put<Customer>(`/customers/${id}`, data).then((r) => r.data),
  delete: (id: number) => api.delete(`/customers/${id}`),
};
