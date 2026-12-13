import { Checkbox, Radio } from 'antd';
import { useQuery } from '@tanstack/react-query';
import api from '../api/client';
import type { DropdownOption } from '../types';
import { NONE_LABEL, NONE_VALUE, normalizeNone } from '../constants/productionSections';

interface Props {
  category: string;
  value?: string[];
  onChange?: (value: string[]) => void;
  disabled?: boolean;
  /** Add a "None of the above" choice that excludes every other one. */
  withNone?: boolean;
  /** Pick exactly one choice (radio buttons). The value is still a list, holding that one choice. */
  single?: boolean;
}

/** Checkbox list whose choices come from Settings → Dropdown Options. */
export default function DropdownCheckboxGroup({ category, value, onChange, disabled, withNone, single }: Props) {
  const { data } = useQuery({
    queryKey: ['dropdown-opts', category],
    queryFn: () => api.get<DropdownOption[]>(`/settings/dropdowns/${category}`).then((r) => r.data),
    staleTime: 60_000,
  });

  const selected = value || [];
  const known = new Set((data || []).map((o) => o.value));
  const options = [
    ...(data || []).map((o) => ({ label: o.label, value: o.value })),
    ...selected.filter((v) => !known.has(v) && v !== NONE_VALUE).map((v) => ({ label: v, value: v })),
    // "None of the above" always comes last.
    ...(withNone ? [{ label: NONE_LABEL, value: NONE_VALUE }] : []),
  ];

  if (single) {
    return (
      <Radio.Group
        options={options}
        value={selected[0]}
        onChange={(e) => onChange?.([e.target.value as string])}
        disabled={disabled}
        style={{ fontSize: 15 }}
      />
    );
  }

  return (
    <Checkbox.Group
      options={options}
      value={selected}
      onChange={(next) => onChange?.(withNone ? normalizeNone(next as string[], selected) : (next as string[]))}
      disabled={disabled}
      style={{ fontSize: 15 }}
    />
  );
}
