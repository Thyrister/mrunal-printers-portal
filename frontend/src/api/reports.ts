import api from './client';

export type ReportPeriod = 'day' | 'week' | 'month' | 'quarter';

export interface PeriodInfo {
  kind: ReportPeriod;
  label: string;
  start: string;
  end: string;
  previous: string;
  next: string;
  timezone: string;
}

export interface MaterialTotal {
  stage: string;
  field: string;
  label: string;
  unit: string | null;
  total: number;
  entries: number;
  unreadable: number;
}

export interface Efficiency {
  wastage_pct: number | null;
  yield_pct: number | null;
  rework_pct: number | null;
  avg_stage_minutes: number | null;
  sheets_per_hour: number | null;
}

export interface PersonWork extends Efficiency {
  user_id: number | null;
  name: string;
  role: string | null;
  active: boolean;
  production_stages: string[];
  jobs_worked: number;
  stages_completed: number;
  reworked: number;
  updates: number;
  active_days: number;
  first_at: string | null;
  last_at: string | null;
  sheets_in: number;
  wastage: number;
  net_output: number;
  timed_stages: number;
  work_seconds: number;
  office_actions: number;
  materials: MaterialTotal[];
}

export interface WorkSummary {
  period: PeriodInfo;
  team: {
    stages_completed: number;
    reworked: number;
    updates: number;
    sheets_in: number;
    wastage: number;
    net_output: number;
    office_actions: number;
    people_active: number;
    jobs_worked: number;
    wastage_pct: number | null;
  };
  people: PersonWork[];
}

export interface StageWork extends Efficiency {
  stage: string;
  completed: number;
  reworked: number;
  updates: number;
  sheets_in: number;
  wastage: number;
  net_output: number;
  work_seconds: number;
}

export interface WorkEntry {
  id: number;
  order_id: number;
  job_number: number | null;
  job_name: string | null;
  stage: string;
  event: 'started' | 'updated' | 'completed' | 'reopened';
  source: 'user' | 'auto' | 'backfill';
  qty_in: number | null;
  wastage: number | null;
  net_qty: number | null;
  materials: Record<string, { raw: string; value: number | null; unit: string | null }>;
  changed_fields: string[];
  duration_seconds: number | null;
  occurred_at: string;
  standing: boolean | null;
}

export interface WorkDetail {
  period: PeriodInfo;
  person: PersonWork;
  by_stage: StageWork[];
  by_day: { day: string; stages_completed: number; net_output: number; updates: number }[];
  jobs: {
    order_id: number;
    job_number: number | null;
    job_name: string | null;
    party_name: string | null;
    job_status: string | null;
    stages: string[];
    completed_stages: string[];
    updates: number;
    net_output: number;
    wastage: number;
    last_at: string;
  }[];
  office: { table: string; action: string; count: number }[];
  entries: WorkEntry[];
  entry_limit: number;
}

export const reportsApi = {
  work: (period: ReportPeriod, on: string) =>
    api.get<WorkSummary>('/reports/work', { params: { period, on } }).then((r) => r.data),
  person: (userId: number, period: ReportPeriod, on: string) =>
    api.get<WorkDetail>(`/reports/work/${userId}`, { params: { period, on } }).then((r) => r.data),
  exportCsv: (period: ReportPeriod, on: string) =>
    api.get('/reports/work/export', { params: { period, on }, responseType: 'blob' }).then((r) => r.data as Blob),
};
