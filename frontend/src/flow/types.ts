// ── Types for the department-flow prototype ──

export type FlowRole = 'sales' | 'production_planning' | 'purchasing';

export type EnquiryStatus = 'submitted' | 'under_review' | 'approved' | 'rejected';

export type RequirementStatus =
  | 'pending'
  | 'in_stock'
  | 'shortfall'
  | 'requested'
  | 'ordered'
  | 'received'
  | 'not_found';

export type PurchaseRequestStatus =
  | 'pending'
  | 'order_placed'
  | 'not_found_yet'
  | 'material_received'
  | 'cancelled';

export interface PurchaseRequestEvent {
  id: number;
  status: PurchaseRequestStatus;
  expected_date: string | null;
  note: string | null;
  actor_role: string | null;
  created_at: string | null;
}

export interface RequirementPurchaseRequest {
  id: number;
  status: PurchaseRequestStatus;
  requested_quantity: number;
  expected_date: string | null;
  supplier_name: string | null;
  notes: string | null;
  created_at: string | null;
  updated_at: string | null;
  events: PurchaseRequestEvent[];
}

export interface MaterialRequirement {
  id: number;
  enquiry_id: number;
  material_id: number | null;
  material_name: string;
  unit: string | null;
  required_quantity: number;
  available_stock: number;
  shortfall: number;
  is_fulfilled: boolean;
  status: RequirementStatus;
  available_at: string | null;
  notes: string | null;
  substitute_for_material_id: number | null;
  substitute_for_name: string | null;
  purchase_request: RequirementPurchaseRequest | null;
  created_at: string | null;
}

export interface Readiness {
  can_create_job: boolean;
  blockers: string[];
  total_requirements: number;
  fulfilled_requirements: number;
  awaiting_purchasing: number;
}

export interface SalesEnquiry {
  id: number;
  enquiry_number: number;
  customer_name: string;
  company_name: string;
  job_name: string;
  size: string;
  quantity: number;
  customer_id: number | null;
  contact_person: string | null;
  phone: string | null;
  email: string | null;
  city: string | null;
  paper_type: string | null;
  gsm: number | null;
  printing: string | null;
  cards_per_sheet: number | null;
  rate: number | null;
  delivery_date: string | null;
  notes: string | null;
  status: EnquiryStatus;
  review_notes: string | null;
  order_id: number | null;
  order_number?: number | null;
  order_status?: string | null;
  print_job_id: number | null;
  print_job_number?: number | null;
  print_job_status?: string | null;
  created_by_role: string | null;
  created_at: string | null;
  updated_at: string | null;
  readiness: Readiness;
  requirements?: MaterialRequirement[];
}

export interface MaterialAlternative {
  material_id: number;
  name: string;
  unit: string | null;
  available_stock: number;
  similarity: number;
  spec_distance: number | null;
  covers_requirement: boolean;
  reason: string;
}

export interface AlternativesResponse {
  requirement_id: number;
  material_name: string;
  required_quantity: number;
  available_stock: number;
  alternatives: MaterialAlternative[];
}

export interface MaterialSuggestion {
  material_id: number | null;
  material_name: string;
  unit: string | null;
  required_quantity: number;
  available_stock: number;
  is_fulfilled: boolean;
  matched: boolean;
}

export interface SuggestionsResponse {
  sheets_required: number;
  cards_per_sheet: number;
  suggestions: MaterialSuggestion[];
}

export interface PurchaseRequestRow {
  id: number;
  status: PurchaseRequestStatus;
  requested_quantity: number;
  expected_date: string | null;
  supplier_name: string | null;
  notes: string | null;
  created_at: string | null;
  updated_at: string | null;
  requirement: {
    id: number;
    material_id: number | null;
    material_name: string;
    unit: string | null;
    required_quantity: number;
    available_stock: number;
    status: RequirementStatus;
  } | null;
  enquiry: {
    id: number;
    enquiry_number: number;
    customer_name: string;
    company_name: string;
    job_name: string;
    quantity: number;
    delivery_date: string | null;
    status: EnquiryStatus;
  } | null;
  events: PurchaseRequestEvent[];
}

export interface FlowSummary {
  sales: { total: number; submitted: number; approved: number; rejected: number };
  production_planning: { awaiting_review: number; ready_for_job: number; jobs_created: number };
  purchasing: { open: number; ordered: number; received: number };
}
