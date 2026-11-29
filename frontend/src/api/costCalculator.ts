import api from './client';

export interface CostCalcInputs {
  carton_name: string;
  no_of_cartons: number;
  no_of_colours: number;
  gsm_of_duplex: number;
  sheet_length: number;
  sheet_width: number;
  fitting_per_sheet: number;
  wastage_pct: number;
  cost_of_duplex: number;
  plate_cost: number;
  printing_cost_per_col_per_1000: number;
  lam_film_length: number;
  lam_film_width: number;
  lam_cost: number;
  punching_cost_per_1000: number;
  pasting_cost_per_1000: number;
  e_flute_per_sheet: number;
  margin_pct: number;
  packing_forwarding: number;
  punch_cost: number;
  transport: number;
  box_rate: number;
  notes?: string | null;
}

export interface CostCalcSummaryRow {
  total?: number;
  per_sheet?: number;
  per_box?: number;
  gst?: number;
}

export interface CostCalcResults {
  total_sheets: number;
  print_cycles: number;
  total_gross: number;
  weight_per_gross: number;
  total_weight: number;
  total_duplex_cost: number;
  total_plate_cost: number;
  total_printing_cost: number;
  lamination_cost: number;
  punching_cost: number;
  pasting_cost: number;
  e_flute_cost: number;
  total_material_cost: number;
  total_labour_cost: number;
  total_mfg_cost: number;
  margin_rs: number;
  cost_per_carton: number;
  grand_total: number;
  box_qty: number;
  box_total: number;
  box_grand_total: number;
  summary: Record<string, CostCalcSummaryRow>;
}

export interface CostCalculation extends CostCalcInputs {
  id: number;
  results: CostCalcResults;
  created_by?: number | null;
  created_at: string;
  updated_at: string;
}

export interface CostCalcRate {
  id: number;
  category: string;
  name: string;
  length?: number | null;
  width?: number | null;
  qty?: number | null;
  unit?: string | null;
  rate: number;
  notes?: string | null;
  created_at: string;
  updated_at: string;
}

export const costCalculatorApi = {
  preview: (data: CostCalcInputs) =>
    api.post<CostCalcResults>('/cost-calculator/preview', data).then((r) => r.data),
  list: (q?: string) =>
    api.get<CostCalculation[]>('/cost-calculator/calculations', { params: q ? { q } : {} }).then((r) => r.data),
  get: (id: number) =>
    api.get<CostCalculation>(`/cost-calculator/calculations/${id}`).then((r) => r.data),
  create: (data: CostCalcInputs) =>
    api.post<CostCalculation>('/cost-calculator/calculations', data).then((r) => r.data),
  update: (id: number, data: CostCalcInputs) =>
    api.put<CostCalculation>(`/cost-calculator/calculations/${id}`, data).then((r) => r.data),
  remove: (id: number) =>
    api.delete(`/cost-calculator/calculations/${id}`),
  pdfUrl: (id: number) => `/api/cost-calculator/calculations/${id}/pdf`,
  downloadPdf: (id: number) =>
    api.get(`/cost-calculator/calculations/${id}/pdf`, { responseType: 'blob' }).then((r) => r.data as Blob),

  // Rates
  listRates: (category?: string) =>
    api.get<CostCalcRate[]>('/cost-calculator/rates', { params: category ? { category } : {} }).then((r) => r.data),
  createRate: (data: Omit<CostCalcRate, 'id' | 'created_at' | 'updated_at'>) =>
    api.post<CostCalcRate>('/cost-calculator/rates', data).then((r) => r.data),
  updateRate: (id: number, data: Partial<Omit<CostCalcRate, 'id' | 'created_at' | 'updated_at'>>) =>
    api.put<CostCalcRate>(`/cost-calculator/rates/${id}`, data).then((r) => r.data),
  removeRate: (id: number) =>
    api.delete(`/cost-calculator/rates/${id}`),
};
