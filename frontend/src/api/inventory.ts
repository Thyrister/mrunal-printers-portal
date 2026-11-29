import api from './client';
import type { Material, MaterialPurchase, MaterialDistribution, StockMovement } from '../types';

export const inventoryApi = {
  list: () => api.get<Material[]>('/inventory').then((r) => r.data),
  get: (id: number) =>
    api.get<Material & { purchases: MaterialPurchase[] }>(`/inventory/${id}`).then((r) => r.data),
  create: (data: { name: string; unit: string; consumption_rate?: number; consumption_rate_unit?: string; low_stock_threshold?: number; current_stock?: number }) =>
    api.post<Material>('/inventory', data).then((r) => r.data),
  purchase: (id: number, data: { quantity: number; unit_cost?: number; total_cost?: number; supplier_name?: string; purchase_date: string }) =>
    api.post<MaterialPurchase>(`/inventory/${id}/purchase`, data).then((r) => r.data),
  adjust: (id: number, data: { adjustment_type: '+' | '-'; quantity: number; reason?: string }) =>
    api.post<Material>(`/inventory/${id}/adjust`, data).then((r) => r.data),
  movements: (id: number, params: { page?: number; page_size?: number } = {}) =>
    api
      .get<{ items: StockMovement[]; total: number; page: number; page_size: number }>(`/inventory/${id}/movements`, { params })
      .then((r) => r.data),
  distribution: () => api.get<MaterialDistribution[]>('/inventory/distribution').then((r) => r.data),
};
