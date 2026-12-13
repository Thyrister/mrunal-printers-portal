import api from './client';

export interface FormArtwork {
  file_id: string;
  name: string;
  size: number;
  mime: string;
}

export interface FormSubmission {
  row: number;
  submitted_at: string | null;
  job_name: string | null;
  job_size: string | null;
  qty: number | null;
  gsm: number | null;
  name?: string | null;
  company?: string | null;
  phone?: string | null;
  /** The customer on file with this submission's phone number. */
  customer_id?: number | null;
  customer_name?: string | null;
  artwork: FormArtwork[];
}

export interface FormCustomer {
  id: number;
  name: string;
  company_name: string | null;
  phone?: string | null;
}

export interface FormLookup {
  query: string;
  /** Set when the search was a phone number. */
  phone: string | null;
  /** The one customer the search points at, when it is clear which. */
  customer: FormCustomer | null;
  customers: FormCustomer[];
  submissions: FormSubmission[];
}

export const googleFormsApi = {
  /** Search by phone number, customer name or company name. */
  lookup: (q: string) =>
    api.get<FormLookup>('/google-forms/lookup', { params: { q } }).then((r) => r.data),
  importArtwork: (orderId: number, fileIds: string[]) =>
    api.post('/google-forms/import-artwork', { order_id: orderId, file_ids: fileIds }).then((r) => r.data),
};
