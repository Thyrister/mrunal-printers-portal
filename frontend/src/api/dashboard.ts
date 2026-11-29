import api from './client';
import type { DashboardSummary, MonthlySalesData, JobsSummary, MaterialStatus, PrintJob, OrderHeatmapEntry } from '../types';

export interface DeliveryTrackerItem {
  id: number;
  order_number: number;
  customer_name: string;
  po_number: string | null;
  deliver_by_date: string | null;
  status: string;
  total: number;
  days_remaining: number;
}

export interface DeliveryTrackerData {
  overdue: DeliveryTrackerItem[];
  due_today: DeliveryTrackerItem[];
  due_this_week: DeliveryTrackerItem[];
  upcoming: DeliveryTrackerItem[];
  summary: {
    overdue_count: number;
    due_today_count: number;
    due_this_week_count: number;
    upcoming_count: number;
  };
}

export const dashboardApi = {
  summary: () => api.get<DashboardSummary>('/dashboard/summary').then((r) => r.data),
  salesByMonth: (year?: number) =>
    api.get<MonthlySalesData[]>('/dashboard/sales-by-month', { params: year ? { year } : {} }).then((r) => r.data),
  jobsSummary: () => api.get<JobsSummary>('/dashboard/jobs-summary').then((r) => r.data),
  overdueJobs: () => api.get<PrintJob[]>('/dashboard/overdue-jobs').then((r) => r.data),
  materialStatus: () => api.get<MaterialStatus[]>('/dashboard/material-status').then((r) => r.data),
  ordersHeatmap: (days = 90) =>
    api.get<OrderHeatmapEntry[]>('/dashboard/orders-heatmap', { params: { days } }).then((r) => r.data),
  deliveryTracker: () => api.get<DeliveryTrackerData>('/dashboard/delivery-tracker').then((r) => r.data),
};
