import { useEffect, useState } from 'react';
import {
  Alert, Button, DatePicker, Descriptions, Form, Input, InputNumber, Modal, Popconfirm, Progress, Select, Space,
  Spin, Table, Tag, Typography, message,
} from 'antd';
import { CopyOutlined, DeleteOutlined, MailOutlined } from '@ant-design/icons';
import { useMutation, useQuery } from '@tanstack/react-query';
import dayjs from 'dayjs';
import { ordersApi } from '../../api/orders';
import type { Order, PaymentMethod, PurchasePayment } from '../../types';
import { notifyMissingFields } from '../../utils/formValidation';

const rupees = (v: number) => `₹${v.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

export const PAYMENT_METHOD_LABELS: Record<PaymentMethod, string> = {
  cash: 'Cash',
  upi: 'UPI',
  bank_transfer: 'Bank Transfer',
  cheque: 'Cheque',
  other: 'Other',
};

/** Paid / total summary shown in the Payment Recorded column. */
export function PaymentSummary({ order }: { order: Order }) {
  const total = Number(order.total || 0);
  const paid = Number(order.amount_paid || 0);
  if (order.status === 'draft' || order.status === 'placed' || order.status === 'cancelled') {
    return <Typography.Text type="secondary">{order.status === 'cancelled' ? '—' : 'After receiving'}</Typography.Text>;
  }
  const fullyPaid = order.balance_due <= 0;
  const percent = total > 0 ? Math.min(100, Math.round((paid / total) * 100)) : 100;
  return (
    <div style={{ minWidth: 150 }}>
      <Space size={4} wrap>
        <Typography.Text strong>{rupees(paid)}</Typography.Text>
        <Typography.Text type="secondary">/ {rupees(total)}</Typography.Text>
      </Space>
      <Progress percent={percent} size="small" showInfo={false} status={fullyPaid ? 'success' : 'active'} style={{ margin: '2px 0' }} />
      {fullyPaid ? (
        <Tag color="success">Fully paid</Tag>
      ) : paid > 0 ? (
        <Tag color="warning">Due {rupees(order.balance_due)}</Tag>
      ) : (
        <Tag color="error">Unpaid</Tag>
      )}
    </div>
  );
}

interface PaymentModalProps {
  order: Order | null;
  canDelete: boolean;
  /** Whether the user may record payments, or only look at them. */
  canRecord?: boolean;
  onClose: () => void;
  onChanged: (order: Order) => void;
}

export function RecordPaymentModal({ order, canDelete, canRecord = true, onClose, onChanged }: PaymentModalProps) {
  const [form] = Form.useForm();
  const [current, setCurrent] = useState<Order | null>(order);

  useEffect(() => {
    setCurrent(order);
    if (order) {
      form.resetFields();
      form.setFieldsValue({ amount: order.balance_due, paid_on: dayjs(), method: 'bank_transfer' });
    }
  }, [order, form]);

  const afterChange = (updated: Order) => {
    setCurrent(updated);
    onChanged(updated);
    form.resetFields();
    form.setFieldsValue({ amount: updated.balance_due, paid_on: dayjs(), method: 'bank_transfer' });
  };

  const recordMut = useMutation({
    mutationFn: (values: any) =>
      ordersApi.recordPayment(current!.id, {
        amount: Number(values.amount),
        paid_on: values.paid_on.format('YYYY-MM-DD'),
        method: values.method || null,
        reference: values.reference || null,
        notes: values.notes || null,
      }),
    onSuccess: (updated) => {
      message.success(updated.balance_due <= 0 ? 'Payment recorded. The order is now fully paid.' : 'Payment recorded');
      afterChange(updated);
    },
    onError: (e: any) => message.error(e.response?.data?.detail || 'Failed to record payment'),
  });

  const deleteMut = useMutation({
    mutationFn: (paymentId: number) => ordersApi.deletePayment(current!.id, paymentId),
    onSuccess: (updated) => {
      message.success('Payment removed');
      afterChange(updated);
    },
    onError: (e: any) => message.error(e.response?.data?.detail || 'Failed to remove payment'),
  });

  if (!current) return null;
  const fullyPaid = current.balance_due <= 0;
  const editable = current.status === 'received';

  return (
    <Modal
      title={`Payments - Purchase Order #${current.order_number}`}
      open={!!order}
      onCancel={onClose}
      footer={<Button onClick={onClose}>Close</Button>}
      width={720}
      destroyOnClose
    >
      <Descriptions size="small" column={3} bordered style={{ marginBottom: 16 }}>
        <Descriptions.Item label="Order Total">{rupees(current.total)}</Descriptions.Item>
        <Descriptions.Item label="Paid">{rupees(current.amount_paid)}</Descriptions.Item>
        <Descriptions.Item label="Balance Due">
          <Typography.Text strong type={fullyPaid ? 'success' : 'danger'}>{rupees(current.balance_due)}</Typography.Text>
        </Descriptions.Item>
      </Descriptions>

      <Table<PurchasePayment>
        size="small"
        rowKey="id"
        pagination={false}
        dataSource={current.payments}
        locale={{ emptyText: 'No payments recorded yet' }}
        style={{ marginBottom: 16 }}
        columns={[
          { title: 'Date', dataIndex: 'paid_on', width: 110, render: (d: string) => dayjs(d).format('DD MMM YYYY') },
          { title: 'Amount', dataIndex: 'amount', align: 'right' as const, width: 120, render: (v: number) => rupees(v) },
          { title: 'Mode', dataIndex: 'method', width: 120, render: (m: PaymentMethod | null) => (m ? PAYMENT_METHOD_LABELS[m] : '—') },
          { title: 'Reference', dataIndex: 'reference', render: (v: string | null) => v || '—' },
          { title: 'Notes', dataIndex: 'notes', render: (v: string | null) => v || '—' },
          ...(canDelete && editable
            ? [{
                title: '',
                key: 'del',
                width: 44,
                render: (_: unknown, p: PurchasePayment) => (
                  <Popconfirm title="Remove this payment?" onConfirm={() => deleteMut.mutate(p.id)}>
                    <Button type="text" danger size="small" icon={<DeleteOutlined />} />
                  </Popconfirm>
                ),
              }]
            : []),
        ]}
      />

      {fullyPaid ? (
        <Alert
          type="success"
          showIcon
          message="Payment complete"
          description={editable ? 'Close this window and use "Complete & Paid" to close the purchase order.' : undefined}
        />
      ) : !canRecord ? (
        <Alert type="info" showIcon message="You can view payments but not record them." />
      ) : !editable ? (
        <Alert type="info" showIcon message="Payments can be recorded once the purchase order is received." />
      ) : (
        <Form form={form} layout="vertical" onFinish={(v) => recordMut.mutate(v)} onFinishFailed={notifyMissingFields()}>
          <Typography.Text strong style={{ display: 'block', marginBottom: 8 }}>Record a payment</Typography.Text>
          <Space wrap align="start" size={12}>
            <Form.Item
              name="amount"
              label="Amount"
              rules={[
                { required: true, message: 'Enter the amount paid' },
                { type: 'number', min: 0.01, max: current.balance_due, message: `Between ₹0.01 and ${rupees(current.balance_due)}` },
              ]}
            >
              <InputNumber prefix="₹" min={0} step={0.01} precision={2} style={{ width: 160 }} />
            </Form.Item>
            <Form.Item name="paid_on" label="Paid On" rules={[{ required: true, message: 'Pick the payment date' }]}>
              <DatePicker style={{ width: 150 }} />
            </Form.Item>
            <Form.Item name="method" label="Mode">
              <Select
                style={{ width: 150 }}
                options={Object.entries(PAYMENT_METHOD_LABELS).map(([value, label]) => ({ value, label }))}
              />
            </Form.Item>
            <Form.Item name="reference" label="Reference / UTR / Cheque No.">
              <Input maxLength={100} style={{ width: 200 }} />
            </Form.Item>
          </Space>
          <Form.Item name="notes" label="Notes">
            <Input.TextArea rows={2} maxLength={1000} />
          </Form.Item>
          <Button type="primary" htmlType="submit" loading={recordMut.isPending}>Record Payment</Button>
        </Form>
      )}
    </Modal>
  );
}

export function DraftEmailModal({ order, onClose }: { order: Order | null; onClose: () => void }) {
  const { data, isLoading, isError } = useQuery({
    queryKey: ['purchase-order-email', order?.id],
    queryFn: () => ordersApi.purchaseOrderEmail(order!.id),
    enabled: !!order,
    staleTime: 0,
    gcTime: 0,
  });

  const copy = async (text: string, what: string) => {
    try {
      await navigator.clipboard.writeText(text);
      message.success(`${what} copied`);
    } catch {
      message.error('Could not copy. Please select the text and copy it manually.');
    }
  };

  const mailto = data
    ? `mailto:${encodeURIComponent(data.to)}?subject=${encodeURIComponent(data.subject)}&body=${encodeURIComponent(data.body)}`
    : '';

  return (
    <Modal
      title={<span><MailOutlined /> Draft Email - Purchase Order #{order?.order_number}</span>}
      open={!!order}
      onCancel={onClose}
      width={680}
      footer={
        data && (
          <Space wrap>
            <Button icon={<CopyOutlined />} onClick={() => copy(`Subject: ${data.subject}\n\n${data.body}`, 'Email')}>
              Copy All
            </Button>
            <Button type="primary" icon={<MailOutlined />} href={mailto}>
              Open in Email App
            </Button>
            <Button onClick={onClose}>Close</Button>
          </Space>
        )
      }
    >
      {isLoading && <Spin style={{ display: 'block', margin: '24px auto' }} />}
      {isError && <Alert type="error" showIcon message="Could not prepare the email" />}
      {data && (
        <Space direction="vertical" style={{ width: '100%' }} size={12}>
          <div>
            <Typography.Text type="secondary">To</Typography.Text>
            <Input
              value={data.to || 'No email saved for this supplier'}
              readOnly
              addonAfter={data.to ? <CopyOutlined onClick={() => copy(data.to, 'Email address')} /> : undefined}
            />
          </div>
          <div>
            <Typography.Text type="secondary">Subject</Typography.Text>
            <Input value={data.subject} readOnly addonAfter={<CopyOutlined onClick={() => copy(data.subject, 'Subject')} />} />
          </div>
          <div>
            <Space style={{ width: '100%', justifyContent: 'space-between' }}>
              <Typography.Text type="secondary">Message</Typography.Text>
              <Button size="small" type="link" icon={<CopyOutlined />} onClick={() => copy(data.body, 'Message')}>
                Copy message
              </Button>
            </Space>
            <Input.TextArea value={data.body} readOnly autoSize={{ minRows: 10, maxRows: 22 }} style={{ fontFamily: 'monospace', fontSize: 12 }} />
          </div>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            Attach the purchase order PDF (the PDF action on the order) before sending.
          </Typography.Text>
        </Space>
      )}
    </Modal>
  );
}
