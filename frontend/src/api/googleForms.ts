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
  artwork: FormArtwork[];
}

export interface FormLookup {
  phone: string;
  customer: { id: number; name: string; company_name: string | null } | null;
  submissions: FormSubmission[];
}

export const googleFormsApi = {
  lookup: (phone: string) =>
    api.get<FormLookup>('/google-forms/lookup', { params: { phone } }).then((r) => r.data),
  importArtwork: (orderId: number, fileIds: string[]) =>
    api.post('/google-forms/import-artwork', { order_id: orderId, file_ids: fileIds }).then((r) => r.data),
};
