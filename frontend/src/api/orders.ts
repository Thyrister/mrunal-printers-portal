import api from './client';
import type { BillingOption, Order, PaginatedResponse, PaymentMethod } from '../types';
import type { EditBase } from './editConflict';

export interface OrderCreatePayload {
  order_type: 'sale' | 'purchase';
  /** Save a sales order as an enquiry, to be converted to an order later. */
  enquiry?: boolean;
  customer_id?: number | null;
  supplier_id?: number | null;
  order_date: string;
  po_number?: string | null;
  job_name?: string | null;
  job_description?: string | null;
  job_size?: string | null;
  printing?: string | null;
  printing_front?: number | null;
  printing_back?: number | null;
  surface_finishing?: string[];
  punching?: string[];
  pasting?: string[];
  slitting?: string[];
  hsl_coating?: string[];
  billing_options?: BillingOption[];
  paper_type?: string | null;
  gsm?: number | null;
  ups?: number | null;
  qty?: number | null;
  sheet_quantity?: number | null;
  rate?: number | null;
  tax_rate: number;
  received_date?: string | null;
  deliver_by_date?: string | null;
  notes?: string;
  assigned_to?: number | null;
  items?: {
    material_id: number;
    description?: string | null;
    quantity: number;
    unit_price: number;
  }[];
}

export interface PurchasePaymentPayload {
  amount: number;
  paid_on: string;
  method?: PaymentMethod | null;
  reference?: string | null;
  notes?: string | null;
}

export interface PurchaseOrderEmail {
  to: string;
  subject: string;
  body: string;
}

export const ordersApi = {
  list: (params: { page?: number; page_size?: number; order_type?: string; status?: string; customer_id?: number }) =>
    api.get<PaginatedResponse<Order>>('/orders', { params }).then((r) => r.data),
  get: (id: number) => api.get<Order>(`/orders/${id}`).then((r) => r.data),
  create: (data: OrderCreatePayload) => api.post<Order>('/orders', data).then((r) => r.data),
  update: (id: number, data: Partial<OrderCreatePayload>, base?: EditBase) =>
    api.put<Order>(`/orders/${id}`, base ? { ...data, base } : data).then((r) => r.data),
  convert: (id: number) => api.post<Order>(`/orders/${id}/convert`).then((r) => r.data),
  confirm: (id: number) => api.post<Order>(`/orders/${id}/confirm`).then((r) => r.data),
  receive: (id: number) => api.post<Order>(`/orders/${id}/receive`).then((r) => r.data),
  complete: (id: number) => api.post<Order>(`/orders/${id}/complete`).then((r) => r.data),
  cancel: (id: number) => api.post<Order>(`/orders/${id}/cancel`).then((r) => r.data),
  downloadInvoice: (id: number) => api.get(`/orders/${id}/invoice`, { responseType: 'blob' }).then((r) => r.data),
  purchaseOrderPdf: (id: number) =>
    api.get(`/orders/${id}/purchase-order-pdf`, { responseType: 'blob' }).then((r) => r.data as Blob),
  purchaseOrderEmail: (id: number) =>
    api.get<PurchaseOrderEmail>(`/orders/${id}/purchase-order-email`).then((r) => r.data),
  recordPayment: (id: number, data: PurchasePaymentPayload) =>
    api.post<Order>(`/orders/${id}/payments`, data).then((r) => r.data),
  deletePayment: (id: number, paymentId: number) =>
    api.delete<Order>(`/orders/${id}/payments/${paymentId}`).then((r) => r.data),
  share: (id: number) =>
    api.post<{ share_token: string; order_number: number }>(`/orders/${id}/share`).then((r) => r.data),
};
