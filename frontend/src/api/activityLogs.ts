import api from './client';

export interface ActivityLog {
  id: number;
  action: string;
  table_name: string;
  entity_label: string;
  record_id: number;
  entity_name: string | null;
  user_id: number | null;
  user_email: string | null;
  user_role: string | null;
  ip_address: string | null;
  user_agent: string | null;
  description: string | null;
  old_values: any;
  new_values: any;
  created_at: string;
}

export interface ActivityLogPage {
  items: ActivityLog[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface ActivityLogStats {
  by_action: { action: string; count: number }[];
  by_entity: { table_name: string; label: string; count: number }[];
  top_users: { user_email: string; count: number }[];
}

export interface EntityTypeOption {
  value: string;
  label: string;
}

export interface ActivityLogFilters {
  page?: number;
  page_size?: number;
  action?: string;
  table_name?: string;
  user_id?: number;
  user_email?: string;
  search?: string;
  date_from?: string;
  date_to?: string;
}

export const activityLogsApi = {
  list: (filters: ActivityLogFilters = {}) =>
    api.get<ActivityLogPage>('/activity-logs', { params: filters }).then((r) => r.data),
  stats: () => api.get<ActivityLogStats>('/activity-logs/stats').then((r) => r.data),
  entityTypes: () =>
    api.get<EntityTypeOption[]>('/activity-logs/entity-types').then((r) => r.data),
};
