import type { ProductionSection } from '../types';

// Sections whose operator records wastage. Mirrors WASTAGE_SECTIONS in the backend.
const WASTAGE_SECTIONS: ProductionSection[] = [
  'printing',
  'uv',
  'lamination',
  'aqua',
  'punching',
  'pasting',
  'slitting',
  'coating',
  'final_cutting',
];

export interface AllowanceStep {
  /** Allowance left when the section starts. */
  available: number;
  /** Allowance left after the section's wastage; negative once overdrawn. */
  left: number;
  /** Sheets that now come off the sheet quantity because the allowance had run out. */
  deducted: number;
}

const num = (v: unknown): number => {
  const n = Number(v ?? 0);
  return Number.isFinite(n) ? n : 0;
};

/**
 * How the job card's Wastage Allowance is used up, section by section. Each
 * section's wastage comes out of the allowance first; only what the allowance
 * cannot cover reduces the sheet quantity. Mirrors `allowance_trail` in the backend.
 */
export function allowanceTrail(
  values: Record<string, unknown>,
  active: ProductionSection[],
): Record<string, AllowanceStep> {
  let left = Math.max(0, num(values.wastage_allowance));
  const trail: Record<string, AllowanceStep> = {};
  for (const sec of active) {
    const available = left;
    const wastage = WASTAGE_SECTIONS.includes(sec) ? num(values[`${sec}_wastage`]) : 0;
    const deducted = Math.max(0, wastage - Math.max(available, 0));
    left = available - wastage;
    trail[sec] = { available, left, deducted };
  }
  return trail;
}

export type AllowanceTone = 'green' | 'blue' | 'yellow' | 'red' | 'neutral';

/**
 * Colour for the allowance still left, as a share of what was allocated:
 * green above 60%, blue above 40%, yellow above 20%, red for the rest (20% or
 * less, used up, or overdrawn so sheets are being deducted). No allowance set
 * and nothing overdrawn: neutral.
 */
export function allowanceTone(left: number, allocated: number): AllowanceTone {
  if (allocated <= 0) return left < 0 ? 'red' : 'neutral';
  const pct = (left / allocated) * 100;
  if (pct > 60) return 'green';
  if (pct > 40) return 'blue';
  if (pct > 20) return 'yellow';
  return 'red';
}

export const ALLOWANCE_COLORS: Record<AllowanceTone, { bg: string; border: string; text: string }> = {
  green: { bg: '#f6ffed', border: '#52c41a', text: '#237804' },
  blue: { bg: '#e6f4ff', border: '#1677ff', text: '#0958d9' },
  yellow: { bg: '#fffbe6', border: '#faad14', text: '#ad6800' },
  red: { bg: '#fff1f0', border: '#ff4d4f', text: '#cf1322' },
  neutral: { bg: '#fafafa', border: '#d9d9d9', text: '#595959' },
};
