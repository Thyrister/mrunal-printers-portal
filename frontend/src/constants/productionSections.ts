import type { ProductionSection } from '../types';

// Every production stage, in the order a job card moves through them.
export const SECTION_ORDER: ProductionSection[] = [
  'printing',
  'uv',
  'lamination',
  'aqua',
  'punching',
  'pasting',
  'slitting',
  'coating',
  'final_cutting',
  'packing',
  'transport',
];

export const SECTION_LABELS: Record<string, string> = {
  information: 'Information',
  cutting: 'Cutting',
  printing: 'Printing',
  uv: 'UV / Drip',
  lamination: 'Lamination',
  aqua: 'Aqua',
  punching: 'Punching',
  pasting: 'Pasting',
  slitting: 'Slitting',
  coating: 'Coating',
  final_cutting: 'Final Cutting',
  packing: 'Type of Packing',
  transport: 'Transport',
  other: 'Other',
};

// "None of the above" in the order's tick-box groups is stored as ['none'], on
// its own. In the Printing field it is stored as this text.
export const NONE_VALUE = 'none';
export const NONE_LABEL = 'None of the above';

export const withoutNone = (values?: string[] | null): string[] =>
  (values ?? []).filter((v) => v !== NONE_VALUE);

/**
 * Thinner is only used with solvent based coating. Water based coating (or
 * "None of the above") has no thinner. With no HSL Coating choice at all
 * (older job cards) the Thinner field stays available.
 */
export const coatingNeedsThinner = (hslCoating?: string[] | null): boolean => {
  const values = withoutNone(hslCoating);
  if ((hslCoating ?? []).length === 0) return true;
  return values.some((v) => v.toLowerCase().includes('solvent'));
};

/**
 * The finished unit named by the sales order's Job Description. Final Cutting
 * labels its output with this: Blister card → Card, Box Carton → Carton,
 * Job Work (and anything else) → Sheet.
 */
export const finishedUnit = (jobDescription?: string | null): 'Card' | 'Carton' | 'Sheet' => {
  const text = (jobDescription ?? '').trim().toLowerCase();
  if (text === 'blister card') return 'Card';
  if (text === 'box carton') return 'Carton';
  return 'Sheet';
};

/** "Final QTY" on Final Cutting, renamed for the job description. */
export const finalReadyQtyLabel = (jobDescription?: string | null): string =>
  `Final Ready ${finishedUnit(jobDescription)} Qty`;

/** "Ready Sheet" on Final Cutting, renamed for the job description. */
export const readyQtyLabel = (jobDescription?: string | null): string =>
  `Ready ${finishedUnit(jobDescription)} Qty`;

/** True when the order actually prints (something other than None of the above). */
export const hasPrinting = (printing?: string | null): boolean => {
  const text = (printing ?? '').trim();
  return text !== '' && text.toLowerCase() !== NONE_LABEL.toLowerCase();
};

/**
 * Antd `normalize` for a group with a "None of the above" tick box. Ticking it
 * clears every other choice; ticking anything else clears it.
 */
export function normalizeNone(next: string[] = [], prev: string[] = []): string[] {
  if (!next.includes(NONE_VALUE)) return next;
  if (!prev.includes(NONE_VALUE)) return [NONE_VALUE];
  return next.filter((v) => v !== NONE_VALUE);
}

interface ActiveSectionInput {
  job_description?: string | null;
  surface_finishing?: string[] | null;
  pasting?: string[] | null;
  uv_status?: string | null;
  lamination_status?: string | null;
  aqua_status?: string | null;
  pasting_status?: string | null;
  slitting_status?: string | null;
}

// Jobs with a fixed route through production, whatever was ticked on the order.
// Final Cutting is the "cutting" step. Mirrors CARTON_FLOW / BLISTER_CARD_FLOW
// in the backend.
const CARTON_FLOW: ProductionSection[] = ['printing', 'punching', 'pasting', 'packing', 'transport'];
const BLISTER_CARD_FLOW: ProductionSection[] = [
  'printing', 'punching', 'lamination', 'slitting', 'coating', 'final_cutting', 'packing', 'transport',
];

export const productFlow = (jobDescription?: string | null): ProductionSection[] | null => {
  const text = (jobDescription ?? '').trim().toLowerCase();
  if (text.includes('carton')) return CARTON_FLOW;
  if (text.includes('blister')) return BLISTER_CARD_FLOW;
  return null;
};

export type OrderChoice = 'surface_finishing' | 'punching' | 'pasting' | 'slitting' | 'hsl_coating';

/**
 * The production choices a sales order asks for, given its job description: only
 * those for stages on a carton's or blister card's fixed route (a blister card
 * has no Pasting, a carton no Surface and Finishing, only a blister card has
 * Slitting). Any other job keeps the rest. Mirrors `order_choice_fields` in the backend.
 */
export function orderChoiceFields(jobDescription?: string | null): OrderChoice[] {
  const flow = productFlow(jobDescription);
  if (!flow) return ['surface_finishing', 'punching', 'pasting', 'hsl_coating'];
  const fields: OrderChoice[] = [];
  if (flow.some((s) => s === 'uv' || s === 'lamination' || s === 'aqua')) fields.push('surface_finishing');
  if (flow.includes('punching')) fields.push('punching');
  if (flow.includes('pasting')) fields.push('pasting');
  if (flow.includes('slitting')) fields.push('slitting');
  if (flow.includes('coating')) fields.push('hsl_coating');
  return fields;
}

/** Surface and Finishing tick boxes that make sense on a fixed route: the
 * finish of each surface stage on it, plus OGR. Other jobs get every option. */
export function surfaceFinishValues(jobDescription?: string | null): string[] | null {
  const flow = productFlow(jobDescription);
  if (!flow) return null;
  return [...SURFACE_SECTION_FINISH.filter(([s]) => flow.includes(s)).map(([, f]) => f), 'ogr'];
}

// Which sales-order finish gives each surface section.
const SURFACE_SECTION_FINISH: [ProductionSection, string][] = [
  ['uv', 'uv_drip'],
  ['lamination', 'lamination'],
  ['aqua', 'aqua'],
];

/**
 * The production sections a job card goes through. A carton or a blister card
 * follows its fixed route (`productFlow`). For other jobs UV/Drip, Lamination
 * and Aqua each get a section only when the order ticked them, Pasting only when
 * it asked for pasting, and Slitting only once started. A section that was
 * already started stays visible. Mirrors `active_sections` in the backend.
 */
export function activeSections(job: ActiveSectionInput): ProductionSection[] {
  const flow = productFlow(job.job_description);
  if (flow) return flow;
  const chosen = withoutNone(job.surface_finishing);
  const status = job as unknown as Record<string, string | null | undefined>;
  const skipped = new Set<ProductionSection>();
  for (const [section, finish] of SURFACE_SECTION_FINISH) {
    if (!chosen.includes(finish) && (status[`${section}_status`] ?? 'pending') === 'pending') {
      skipped.add(section);
    }
  }
  if (!withoutNone(job.pasting).length && (job.pasting_status ?? 'pending') === 'pending') {
    skipped.add('pasting');
  }
  if ((job.slitting_status ?? 'pending') === 'pending') skipped.add('slitting');
  return SECTION_ORDER.filter((s) => !skipped.has(s));
}

const EXCLUSIVE_FINISHES = ['uv_drip', 'lamination', 'aqua'];

/**
 * Antd `normalize` for the Surface and Finishing tick boxes: UV/Drip,
 * Lamination and Aqua are mutually exclusive, so ticking one clears the others.
 * OGR (Food Grade) can go with any of them.
 */
export function normalizeFinishes(next: string[] = [], prev: string[] = []): string[] {
  next = normalizeNone(next, prev);
  if (next.includes(NONE_VALUE)) return next;
  const picked = next.filter((v) => EXCLUSIVE_FINISHES.includes(v));
  if (picked.length <= 1) return next;
  const added = picked.find((v) => !prev.includes(v)) ?? picked[picked.length - 1];
  return next.filter((v) => !EXCLUSIVE_FINISHES.includes(v) || v === added);
}

export interface StageMaterial {
  field: string;
  label: string;
  unit: string | null;
}

// What each stage's operators enter at the end of the day (mirrors the
// server's STAGE_MATERIALS and day_end_materials).
const STAGE_MATERIALS: Partial<Record<ProductionSection, StageMaterial[]>> = {
  printing: [
    { field: 'ink_c', label: 'Ink C', unit: 'Kg' },
    { field: 'ink_m', label: 'Ink M', unit: 'Kg' },
    { field: 'ink_y', label: 'Ink Y', unit: 'Kg' },
    { field: 'ink_k', label: 'Ink K', unit: 'Kg' },
    { field: 'ink_sp1', label: 'Special ink 1', unit: 'Kg' },
    { field: 'ink_sp2', label: 'Special ink 2', unit: 'Kg' },
    { field: 'ink_sp3', label: 'Special ink 3', unit: 'Kg' },
    { field: 'ink_sp4', label: 'Special ink 4', unit: 'Kg' },
  ],
  uv: [
    { field: 'gloss_uv', label: 'Gloss UV', unit: 'Ltr' },
    { field: 'matt_uv', label: 'Matt UV', unit: 'Ltr' },
    { field: 'drip', label: 'Drip', unit: 'Ltr' },
  ],
  lamination: [
    { field: 'uv_film', label: 'Film', unit: 'Kg' },
    { field: 'uv_gum', label: 'Gum', unit: 'Kg' },
  ],
  aqua: [{ field: 'aqua', label: 'Chemical', unit: 'Ltr' }],
  coating: [{ field: 'thinner', label: 'Thinner', unit: 'Ltr' }],
};
const OGR: StageMaterial = { field: 'food_grade', label: 'OGR (Food Grade)', unit: 'Ltr' };

export const dayEndMaterials = (
  section: ProductionSection,
  surfaceFinishing: string[],
  needsThinner: boolean,
): StageMaterial[] => {
  const items = [...(STAGE_MATERIALS[section] ?? [])];
  if (['uv', 'lamination', 'aqua'].includes(section) && surfaceFinishing.includes('ogr')) items.push(OGR);
  return section === 'coating' && !needsThinner ? [] : items;
};
