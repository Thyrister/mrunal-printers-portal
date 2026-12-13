import api from './client';
import type { DayEndSheet } from '../types';

export interface DayEndEntry {
  order_id: number;
  stage: string;
  materials: Record<string, number | null>;
}

export const dayEndApi = {
  get: (date?: string) =>
    api.get<DayEndSheet>('/day-end', { params: date ? { date } : undefined }).then((r) => r.data),
  submit: (date: string, entries: DayEndEntry[]) =>
    api.put<DayEndSheet>('/day-end', { date, entries }).then((r) => r.data),
};
