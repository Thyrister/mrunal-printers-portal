import type { ProductionSection } from '../types';

// Every production stage, in the order a job card moves through them.
export const SECTION_ORDER: ProductionSection[] = [
  'printing',
  'uv',
  'lamination',
  'aqua',
  'punching',
  'pasting',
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
  surface_finishing?: string[] | null;
  pasting?: string[] | null;
  uv_status?: string | null;
  lamination_status?: string | null;
  aqua_status?: string | null;
  pasting_status?: string | null;
}

// Which sales-order finish gives each surface section.
const SURFACE_SECTION_FINISH: [ProductionSection, string][] = [
  ['uv', 'uv_drip'],
  ['lamination', 'lamination'],
  ['aqua', 'aqua'],
];

/**
 * The production sections a job card goes through. UV/Drip, Lamination and Aqua
 * each get a section only when the order ticked them, and Pasting only when it
 * asked for pasting. A section that was already started stays visible.
 * Mirrors `active_sections` in the backend.
 */
export function activeSections(job: ActiveSectionInput): ProductionSection[] {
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
