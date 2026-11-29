import api from './client';
import type { AccessSnapshot, PermissionKey } from '../types';

export const accessApi = {
  get: () => api.get<AccessSnapshot>('/access').then((r) => r.data),
  setRole: (role: string, permissions: PermissionKey[]) =>
    api.put<AccessSnapshot>(`/access/${role}`, { permissions }).then((r) => r.data),
  resetRole: (role: string) => api.post<AccessSnapshot>(`/access/${role}/reset`).then((r) => r.data),
};
