import { Tag, Tooltip } from 'antd';
import {
  CheckCircleFilled,
  ClockCircleFilled,
  ExclamationCircleFilled,
  SendOutlined,
  ShoppingCartOutlined,
  StopFilled,
  InboxOutlined,
} from '@ant-design/icons';
import type { EnquiryStatus, PurchaseRequestStatus, RequirementStatus } from './types';

export const ENQUIRY_LABELS: Record<EnquiryStatus, { color: string; label: string }> = {
  submitted: { color: 'blue', label: 'Submitted' },
  under_review: { color: 'gold', label: 'Under Review' },
  approved: { color: 'green', label: 'Approved' },
  rejected: { color: 'red', label: 'Rejected' },
};

export function EnquiryTag({ status }: { status: EnquiryStatus }) {
  const s = ENQUIRY_LABELS[status] || { color: 'default', label: status };
  return <Tag color={s.color}>{s.label}</Tag>;
}

const REQUIREMENT_META: Record<
  RequirementStatus,
  { color: string; label: string; icon: React.ReactNode; hint: string }
> = {
  pending: { color: 'default', label: 'Checking', icon: <ClockCircleFilled />, hint: 'Stock not evaluated yet' },
  in_stock: { color: 'green', label: 'In Stock', icon: <CheckCircleFilled />, hint: 'Covered by stock on hand' },
  shortfall: { color: 'orange', label: 'Short', icon: <ExclamationCircleFilled />, hint: 'Not enough stock — substitute it or send it to Purchasing' },
  requested: { color: 'blue', label: 'With Purchasing', icon: <SendOutlined />, hint: 'Raised to Purchasing, awaiting their response' },
  ordered: { color: 'cyan', label: 'Ordered', icon: <ShoppingCartOutlined />, hint: 'Purchasing placed the order — see the expected date' },
  received: { color: 'green', label: 'Received', icon: <InboxOutlined />, hint: 'Material has arrived' },
  not_found: { color: 'red', label: 'Not Found', icon: <StopFilled />, hint: 'Purchasing could not source this yet' },
};

export function RequirementTag({ status }: { status: RequirementStatus }) {
  const s = REQUIREMENT_META[status] || {
    color: 'default', label: status, icon: null, hint: '',
  };
  return (
    <Tooltip title={s.hint}>
      <Tag color={s.color} icon={s.icon}>{s.label}</Tag>
    </Tooltip>
  );
}

export const PR_META: Record<PurchaseRequestStatus, { color: string; label: string }> = {
  pending: { color: 'gold', label: 'Pending' },
  order_placed: { color: 'cyan', label: 'Order Placed' },
  not_found_yet: { color: 'red', label: 'Not Found Yet' },
  material_received: { color: 'green', label: 'Material Received' },
  cancelled: { color: 'default', label: 'Cancelled' },
};

export function PurchaseTag({ status }: { status: PurchaseRequestStatus }) {
  const s = PR_META[status] || { color: 'default', label: status };
  return <Tag color={s.color}>{s.label}</Tag>;
}

/** Compact "3 of 5 sourced" progress label. */
export function SourcedLabel({ done, total }: { done: number; total: number }) {
  if (!total) return <span style={{ color: '#999' }}>No materials yet</span>;
  const all = done === total;
  return (
    <span style={{ color: all ? '#389e0d' : '#d46b08', fontWeight: 500 }}>
      {done} of {total} sourced
    </span>
  );
}
