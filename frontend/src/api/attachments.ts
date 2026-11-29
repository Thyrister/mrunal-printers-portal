import api from './client';

export interface OrderAttachment {
  id: number;
  order_id: number;
  filename: string;
  original_filename: string;
  file_type: string; // 'pdf' | 'image'
  mime_type: string;
  size_bytes: number;
  uploaded_by: number | null;
  uploaded_by_name?: string | null;
  uploaded_at: string;
  download_url: string;
}

export const attachmentsApi = {
  list: (orderId: number) =>
    api.get<OrderAttachment[]>(`/orders/${orderId}/attachments`).then((r) => r.data),

  upload: (orderId: number, file: File, onProgress?: (pct: number) => void) => {
    const fd = new FormData();
    fd.append('file', file);
    return api
      .post<OrderAttachment>(`/orders/${orderId}/attachments`, fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
        onUploadProgress: (e) => {
          if (onProgress && e.total) onProgress(Math.round((e.loaded / e.total) * 100));
        },
      })
      .then((r) => r.data);
  },

  replace: (orderId: number, attachmentId: number, file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    return api
      .put<OrderAttachment>(`/orders/${orderId}/attachments/${attachmentId}`, fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
      .then((r) => r.data);
  },

  remove: (orderId: number, attachmentId: number) =>
    api.delete(`/orders/${orderId}/attachments/${attachmentId}`).then((r) => r.data),

  downloadUrl: (orderId: number, attachmentId: number) =>
    `${(import.meta as any).env.VITE_API_URL || '/api'}/orders/${orderId}/attachments/${attachmentId}/download`,
};
