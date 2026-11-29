/**
 * API client for the department-flow prototype.
 *
 * Deliberately separate from `src/api/client.ts`: the prototype is reachable
 * without signing in, so it must not attach tokens or bounce to /login on 401.
 */
import axios from 'axios';
import type { FlowRole } from './types';

const API_BASE = import.meta.env.VITE_API_URL || '/api';

const flowApi = axios.create({
  baseURL: `${API_BASE}/flow`,
  headers: { 'Content-Type': 'application/json' },
});

// Tell the backend which department is acting, for the audit trail.
flowApi.interceptors.request.use((config) => {
  const role = localStorage.getItem('flow_role') as FlowRole | null;
  if (role) config.headers['X-Flow-Role'] = role;
  return config;
});

export const errorMessage = (e: unknown, fallback: string): string => {
  const err = e as { response?: { data?: { detail?: string } }; message?: string };
  return err?.response?.data?.detail || err?.message || fallback;
};

export default flowApi;
