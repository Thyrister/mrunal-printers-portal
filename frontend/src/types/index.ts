// ── Type Definitions ──

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: 'super_admin' | 'admin' | 'manager' | 'operator';
  /** Stages the user works on; without "jobs.view_all" they only see job cards waiting on these. */
  production_stages: ProductionSection[];
  is_active: boolean;
  created_at: string;
  /** What the user may do (keys from the access catalogue). Only present on /auth/me. */
  permissions?: PermissionKey[];
}

export type PermissionKey =
  | 'dashboard.view'
  | 'customers.view' | 'customers.manage'
  | 'orders.view' | 'orders.manage'
  | 'suppliers.view' | 'suppliers.manage'
  | 'jobs.view_all' | 'jobs.manage'
  | 'inventory.view' | 'inventory.manage'
  | 'financials.view' | 'financials.manage'
  | 'billing.view' | 'billing.manage'
  | 'costing.use' | 'logs.view' | 'reports.view' | 'records.cancel';

export interface PermissionInfo {
  key: PermissionKey;
  label: string;
  group: string;
  description: string;
}

export interface RoleAccess {
  role: 'admin' | 'manager' | 'operator';
  label: string;
  editable: boolean;
  granted: PermissionKey[];
  defaults: PermissionKey[];
}

export interface AccessSnapshot {
  permissions: PermissionInfo[];
  implies: Partial<Record<PermissionKey, PermissionKey>>;
  roles: RoleAccess[];
}

export interface Token {
  access_token: string;
  refresh_token: string;
}

export interface Customer {
  id: number;
  name: string;
  company_name: string | null;
  contact_person: string | null;
  address: string | null;
  city: string | null;
  state: string | null;
  zip_code: string | null;
  phone: string | null;
  email: string | null;
  gst_number: string | null;
  delivery_point: string | null;
  transporter: string | null;
  is_active: boolean;
  created_at: string;
}

export interface Supplier {
  id: number;
  name: string;
  company_name: string | null;
  address: string | null;
  city: string | null;
  state: string | null;
  zip_code: string | null;
  phone: string | null;
  email: string | null;
  gst_number: string | null;
  is_active: boolean;
  created_at: string;
  materials?: { id: number; name: string; unit?: string | null }[];
}

export interface OrderItem {
  id: number;
  material_id: number | null;
  product_name: string;
  description: string | null;
  unit: string | null;
  quantity: number;
  unit_price: number;
  line_total: number;
}

export type BillingOption = 'with_gst' | 'without_gst';

export type PaymentMethod = 'cash' | 'upi' | 'bank_transfer' | 'cheque' | 'other';

export interface PurchasePayment {
  id: number;
  amount: number;
  paid_on: string;
  method: PaymentMethod | null;
  reference: string | null;
  notes: string | null;
  created_at: string;
}

export interface Order {
  id: number;
  order_number: number;
  order_type: 'sale' | 'purchase';
  customer_id: number | null;
  supplier_id: number | null;
  customer_name: string | null;
  supplier_name: string | null;
  order_date: string;
  po_number: string | null;
  job_name: string | null;
  job_description: string | null;
  job_size: string | null; // shown as "Job Size"; also fills the job card's Full Size
  printing: string | null;
  printing_front: number | null;
  printing_back: number | null;
  surface_finishing: string[];
  punching: string[];
  pasting: string[];
  slitting: string[];
  hsl_coating: string[];
  billing_options: BillingOption[];
  // Purchase orders: payments made to the supplier.
  amount_paid: number;
  balance_due: number;
  payments: PurchasePayment[];
  paper_type: string | null;
  gsm: number | null;
  ups: number | null;
  qty: number | null;
  sheet_quantity: number | null;
  rate: number | null;
  subtotal: number;
  tax_rate: number;
  tax_amount: number;
  total: number;
  status: 'enquiry' | 'draft' | 'confirmed' | 'completed' | 'cancelled' | 'placed' | 'received';
  notes: string | null;
  received_date: string | null;
  deliver_by_date: string | null;
  assigned_to: number | null;
  assigned_to_name: string | null;
  items: OrderItem[];
  created_at: string;
  print_job_id?: number | null;
  print_job_number?: number | null;
  print_job_status?: string | null;
}

export interface JobMaterialAllocation {
  id: number;
  material_id: number;
  material_name: string | null;
  material_unit: string | null;
  quantity_assigned: number;
  quantity_used: number;
}

export interface PrintJob {
  id: number;
  job_number: number;
  /** Stage the job card is waiting on, 'done' once every stage is complete. */
  current_stage?: ProductionSection | 'done' | null;
  order_id: number | null;
  order_number: number | null;
  date: string;
  party_name: string;
  customer_id: number | null;
  job_name: string;
  quantity: number;
  delivery_date: string | null;
  // Cutting
  paper_type: string | null;
  paper_gsm: string | null;
  cards_per_sheet: number;
  printing_size: string | null;
  full_size: string | null;
  sheet_quantity: number | null;
  wastage_allowance: number;
  card_size: string | null;
  job_description: string | null;
  printing: string | null;
  printing_front: number | null;
  printing_back: number | null;
  surface_finishing: string[];
  punching: string[];
  pasting: string[];
  slitting: string[];
  hsl_coating: string[];
  ctp_plate_type: string | null;
  plate_quantity: number | null;
  // Printing
  printing_net_qty: number | null;
  printing_wastage: number | null;
  ink_c: string | null;
  ink_m: string | null;
  ink_y: string | null;
  ink_k: string | null;
  ink_sp1: string | null;
  ink_sp2: string | null;
  ink_sp3: string | null;
  ink_sp4: string | null;
  // UV / Lamination
  uv_qty: number | null;
  uv_wastage: number | null;
  uv_net_qty: number | null;
  uv_film: string | null;
  uv_gum: string | null;
  gloss_uv: string | null;
  matt_uv: string | null;
  drip: string | null;
  aqua: string | null;
  // Punching
  punching_qty: number | null;
  punching_wastage: number | null;
  punching_net_qty: number | null;
  // Lamination (Film / Gum are uv_film / uv_gum)
  lamination_qty: number | null;
  lamination_wastage: number | null;
  lamination_net_qty: number | null;
  // Aqua (the Aqua input is `aqua`)
  aqua_qty: number | null;
  aqua_wastage: number | null;
  aqua_net_qty: number | null;
  // Pasting
  pasting_qty: number | null;
  pasting_wastage: number | null;
  pasting_net_qty: number | null;
  // Slitting (blister cards)
  slitting_qty: number | null;
  slitting_wastage: number | null;
  slitting_net_qty: number | null;
  // Coating
  coating_qty: number | null;
  coating_wastage: number | null;
  coating_net_qty: number | null;
  coating_type: string | null;
  food_grade: string | null;
  thinner: string | null;
  // Final Cutting
  final_cutting_wastage: number | null;
  final_qty: number | null;
  // Ready Sheet = final_qty x cards_per_sheet. Computed by the server; the
  // delivered and billed quantity.
  ready_qty: number | null;
  // Packing
  packing_qty: number | null;
  packing_bundles: string | null;
  packing_boxes: string | null;
  // Transport
  transporter: string | null;
  tempo: string | null;
  transport_address: string | null;
  // Misc
  instructions: string | null;
  status: 'created' | 'in_production' | 'printed' | 'delivered' | 'cancelled';
  // Per-section workflow status
  printing_status: SectionStatus;
  uv_status: SectionStatus;
  punching_status: SectionStatus;
  lamination_status: SectionStatus;
  aqua_status: SectionStatus;
  pasting_status: SectionStatus;
  slitting_status: SectionStatus;
  coating_status: SectionStatus;
  final_cutting_status: SectionStatus;
  packing_status: SectionStatus;
  transport_status: SectionStatus;
  // Operator remarks, one per stage
  printing_remarks: string | null;
  uv_remarks: string | null;
  lamination_remarks: string | null;
  aqua_remarks: string | null;
  punching_remarks: string | null;
  pasting_remarks: string | null;
  slitting_remarks: string | null;
  coating_remarks: string | null;
  final_cutting_remarks: string | null;
  packing_remarks: string | null;
  transport_remarks: string | null;
  completed_at: string | null;
  created_at: string;
  materials: JobMaterialAllocation[];
}

export type SectionStatus = 'pending' | 'in_progress' | 'completed';

export type ProductionSection =
  | 'printing'
  | 'uv'
  | 'lamination'
  | 'aqua'
  | 'punching'
  | 'pasting'
  | 'slitting'
  | 'coating'
  | 'final_cutting'
  | 'packing'
  | 'transport';

export interface StageSummary {
  /** True for operators: only their own stages are listed. */
  restricted: boolean;
  stages: { stage: ProductionSection | 'done'; count: number }[];
}

export interface MaterialCalcSuggestion {
  material_id: number | null;
  name: string;
  suggested_quantity: number;
  unit: string;
  available_stock: number;
  matched: boolean;
  note: string | null;
}

export interface MaterialCalcResponse {
  sheets_required: number;
  cards_per_sheet: number;
  suggestions: MaterialCalcSuggestion[];
}

export interface JobUpdateLogEntry {
  id: number;
  print_job_id: number;
  section: string;
  user_id: number | null;
  user_email: string | null;
  user_role: string | null;
  changes: Record<string, { old: unknown; new: unknown }>;
  created_at: string;
}

export interface Material {
  id: number;
  name: string;
  unit: string;
  consumption_rate: number;
  current_stock: number;
  total_consumed: number;
  low_stock_threshold: number;
  is_low_stock: boolean;
}

export type StockMovementKind =
  | 'opening' | 'purchase' | 'po_receipt' | 'po_reversal' | 'sale_issue'
  | 'sale_return' | 'job_issue' | 'job_return' | 'adjustment';

export interface StockMovement {
  id: number;
  kind: StockMovementKind;
  quantity: number;
  balance_after: number;
  order_id: number | null;
  order_number: number | null;
  note: string | null;
  created_by_name: string | null;
  created_at: string;
}

export interface MaterialPurchase {
  id: number;
  material_id: number;
  quantity: number;
  unit_cost: number | null;
  total_cost: number | null;
  supplier_name: string | null;
  purchase_date: string;
}

export interface MaterialDistribution {
  id: number;
  name: string;
  unit: string;
  current_stock: number;
  assigned: number;
  used: number;
  total_consumed: number;
  low_stock_threshold: number;
  is_low_stock: boolean;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface DashboardSummary {
  month_sales: number;
  month_purchases: number;
  month_profit: number;
  month_profit_pct: number;
  year_sales: number;
  year_purchases: number;
  year_profit: number;
  year_profit_pct: number;
  total_customers: number;
  total_stock_value: number;
  active_jobs: number;
  overdue_jobs: number;
  overdue_orders: number;
}

export interface MonthlySalesData {
  month: string;
  sales: number;
  purchases: number;
}

export interface JobsSummary {
  [key: string]: number;
}

export interface MaterialStatus {
  id: number;
  name: string;
  unit: string;
  current_stock: number;
  total_consumed: number;
  low_stock_threshold: number;
  is_low_stock: boolean;
}

export interface OrderHeatmapEntry {
  date: string;
  draft: number;
  confirmed: number;
  completed: number;
  cancelled: number;
}

export interface DropdownOption {
  id: number;
  category: string;
  label: string;
  value: string;
  sort_order: number;
  is_active: boolean;
}

export interface Notification {
  id: number;
  title: string;
  message: string;
  type: 'info' | 'success' | 'warning' | 'error';
  is_read: boolean;
  link: string | null;
  created_at: string;
}

export interface DayEndMaterial {
  field: string;
  label: string;
  unit: string | null;
  /** What this person entered for the day, if anything. */
  value: number | null;
  /** The job card's total so far (all days, everyone). */
  job_total: string | null;
}

export interface DayEndRow {
  order_id: number;
  job_number: number | null;
  order_number: number | null;
  job_name: string | null;
  party_name: string | null;
  job_status: string | null;
  stage: ProductionSection;
  stage_label: string;
  stage_status: SectionStatus | null;
  events: string[];
  materials: DayEndMaterial[];
}

export interface DayEndSheet {
  date: string;
  is_today: boolean;
  closing_time: string;
  notified_at: string | null;
  submitted_at: string | null;
  rows: DayEndRow[];
}
