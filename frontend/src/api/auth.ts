import api from './client';
import type { ProductionSection, Token, User } from '../types';

export const authApi = {
  login: (email: string, password: string) =>
    api.post<Token>('/auth/login', { email, password }).then((r) => r.data),
  me: () => api.get<User>('/auth/me').then((r) => r.data),
  createUser: (data: {
    email: string; password: string; full_name: string; role: string; production_stages?: ProductionSection[];
  }) => api.post<User>('/auth/users', data).then((r) => r.data),
  updateUser: (id: number, data: { full_name?: string; role?: string; production_stages?: ProductionSection[] }) =>
    api.put<User>(`/auth/users/${id}`, data).then((r) => r.data),
  listUsers: () => api.get<User[]>('/auth/users').then((r) => r.data),
  deactivateUser: (id: number) => api.delete(`/auth/users/${id}`).then((r) => r.data),
  activateUser: (id: number) => api.post<User>(`/auth/users/${id}/activate`).then((r) => r.data),
  changePassword: (current_password: string, new_password: string) =>
    api.post('/auth/change-password', { current_password, new_password }).then((r) => r.data),
};
