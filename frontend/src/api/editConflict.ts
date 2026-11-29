import { Modal } from 'antd';

// The values the form was loaded with, sent alongside an edit so the server can
// keep changes other users saved in the meantime.
export type EditBase = Record<string, unknown>;

export interface EditConflict {
  field: string;
  yours: unknown;
  current: unknown;
}

interface ApiError {
  response?: { status?: number; data?: { detail?: string; conflicts?: EditConflict[] } };
}

// Snapshot of `loaded` for just the keys being sent.
export function pickBase(loaded: Record<string, unknown> | undefined | null, payload: object): EditBase | undefined {
  if (!loaded) return undefined;
  const base: EditBase = {};
  for (const key of Object.keys(payload)) {
    if (key in loaded) base[key] = loaded[key] ?? null;
  }
  return base;
}

// Shows the "someone else changed this" dialog. Returns false for any other error.
export function handleEditConflict(error: unknown, onReload: () => void): boolean {
  const res = (error as ApiError)?.response;
  if (res?.status !== 409 || !Array.isArray(res.data?.conflicts)) return false;
  Modal.confirm({
    title: 'Updated by someone else',
    content: res.data?.detail,
    okText: 'Reload latest',
    cancelText: 'Keep editing',
    onOk: onReload,
  });
  return true;
}
