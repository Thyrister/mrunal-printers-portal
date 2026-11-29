import { AutoComplete } from 'antd';
import { useQuery } from '@tanstack/react-query';
import api from '../api/client';
import type { DropdownOption } from '../types';

interface Props {
  category: string;
  value?: string | null;
  onChange?: (value: string | null) => void;
  placeholder?: string;
  disabled?: boolean;
  allowClear?: boolean;
  /** Choices always offered last, whatever Settings holds. */
  extraOptions?: { value: string; label: string }[];
}

/**
 * Dropdown with options fetched from /settings/dropdowns/{category}.
 * Falls back to free-text entry — admins manage the option list from Settings.
 */
export default function DropdownAutoComplete({
  category,
  value,
  onChange,
  placeholder,
  disabled,
  allowClear = true,
  extraOptions = [],
}: Props) {
  const { data } = useQuery({
    queryKey: ['dropdown-opts', category],
    queryFn: () => api.get<DropdownOption[]>(`/settings/dropdowns/${category}`).then((r) => r.data),
    staleTime: 60_000,
  });

  const fromSettings = (data || []).map((o) => ({ value: o.value, label: o.label }));
  // Fixed choices such as "None of the above" go last.
  const options = [
    ...fromSettings.filter((o) => !extraOptions.some((e) => e.value === o.value)),
    ...extraOptions,
  ];

  return (
    <AutoComplete
      value={value ?? undefined}
      onChange={(v) => onChange?.(v ? String(v) : null)}
      options={options}
      placeholder={placeholder}
      disabled={disabled}
      allowClear={allowClear}
      style={{ width: '100%' }}
      filterOption={(input, option) =>
        (option?.label as string)?.toLowerCase().includes(input.toLowerCase()) ||
        (option?.value as string)?.toLowerCase().includes(input.toLowerCase())
      }
    />
  );
}
