import { message } from 'antd';

interface FailedField {
  name: (string | number)[];
}

const prettify = (name: string): string =>
  name.replace(/_/g, ' ').replace(/^\w/, (c) => c.toUpperCase());

/**
 * `onFinishFailed` for antd forms. Pressing submit with required fields empty
 * already shows each one in red; this also says which ones, so nothing is missed
 * on a long form. `labels` maps a field name to the name shown on screen.
 */
export const notifyMissingFields =
  (labels: Record<string, string> = {}) =>
  ({ errorFields }: { errorFields: FailedField[] }) => {
    const names = [
      ...new Set(
        errorFields.map((f) => {
          const key = String(f.name[0]);
          return labels[key] ?? prettify(key);
        }),
      ),
    ];
    if (names.length === 0) return;
    message.error({
      key: 'form-required-fields',
      duration: 6,
      content: `Please fill in the required field${names.length > 1 ? 's' : ''}: ${names.join(', ')}`,
    });
  };
