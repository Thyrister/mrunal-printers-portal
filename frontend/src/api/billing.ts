import api from './client';
import type { BillingOption } from '../types';

export interface Invoice {
  id: number;
  order_number: number;
  invoice_number: string;
  customer_id: number | null;
  customer_name: string | null;
  order_date: string | null;
  received_date: string | null;
  deliver_by_date: string | null;
  po_number: string | null;
  ordered_qty: number | null;
  billed_qty: number | null;
  billed_from_ready_sheet: boolean;
  subtotal: number;
  with_gst: boolean;
  billing_options: BillingOption[];
  tax_rate: number;
  tax_amount: number;
  total: number;
  status: string;
  notes: string | null;
}

export interface InvoiceListResponse {
  items: Invoice[];
  total: number;
  page: number;
  page_size: number;
}

export interface InvoiceItem {
  description: string;
  hsn: string;
  qty: number;
  rate: number;
}

export interface InvoicePrefill {
  with_gst: boolean;
  billing_options: BillingOption[];
  seller: Record<string, string>;
  buyer: Record<string, string>;
  meta: Record<string, string>;
  items: InvoiceItem[];
  tax_rate: number;
  notes: string;
}

export interface CustomInvoiceRequest {
  seller: Record<string, string>;
  buyer: Record<string, string>;
  meta: Record<string, string>;
  items: InvoiceItem[];
  tax_rate: number;
  with_gst: boolean;
  notes: string;
}

export const billingApi = {
  searchInvoices: (params: {
    search?: string;
    customer_id?: number;
    status?: string;
    date_from?: string;
    date_to?: string;
    page?: number;
    page_size?: number;
  }) => api.get<InvoiceListResponse>('/billing/invoices', { params }).then((r) => r.data),

  downloadInvoicePdf: (orderId: number) =>
    api.get(`/billing/invoices/${orderId}/pdf`, { responseType: 'blob' }).then((r) => r.data),

  getInvoicePrefill: (orderId: number, withGst?: boolean) =>
    api.get<InvoicePrefill>(`/billing/invoices/${orderId}/prefill`, { params: { with_gst: withGst } }).then((r) => r.data),

  generateCustomPdf: (data: CustomInvoiceRequest) =>
    api.post('/billing/invoices/generate-pdf', data, { responseType: 'blob' }).then((r) => r.data),
};
