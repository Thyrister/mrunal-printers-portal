import { useState } from 'react';
import {
  Card, Table, Typography, Space, Button, Modal, Select, DatePicker, Input, message,
  Empty, Tag, Grid, List, Alert, Timeline, Segmented,
} from 'antd';
import { EditOutlined, HistoryOutlined } from '@ant-design/icons';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import dayjs from 'dayjs';
import { purchasingApi } from '../api.endpoints';
import { errorMessage } from '../api';
import { PurchaseTag, PR_META } from '../statusTags';
import type { PurchaseRequestRow, PurchaseRequestStatus } from '../types';

const num = (v: number) => Number(v.toFixed(3)).toLocaleString('en-IN');

const STATUS_OPTIONS: { value: PurchaseRequestStatus; label: string }[] = [
  { value: 'pending', label: 'Pending' },
  { value: 'order_placed', label: 'Order Placed' },
  { value: 'not_found_yet', label: 'Not Found Yet' },
  { value: 'material_received', label: 'Material Received' },
  { value: 'cancelled', label: 'Cancelled' },
];

export default function PurchasingList() {
  const qc = useQueryClient();
  const isMobile = !Grid.useBreakpoint().md;
  const [filter, setFilter] = useState<string>('open');
  const [editing, setEditing] = useState<PurchaseRequestRow | null>(null);
  const [status, setStatus] = useState<PurchaseRequestStatus>('pending');
  const [expected, setExpected] = useState<dayjs.Dayjs | null>(null);
  const [supplier, setSupplier] = useState('');
  const [notes, setNotes] = useState('');
  const [historyFor, setHistoryFor] = useState<PurchaseRequestRow | null>(null);

  const { data, isLoading } = useQuery({
    queryKey: ['flow-purchase-requests'],
    queryFn: () => purchasingApi.list(),
    refetchInterval: 15000,
  });

  const updateMut = useMutation({
    mutationFn: () =>
      purchasingApi.update(editing!.id, {
        status,
        expected_date: expected ? expected.format('YYYY-MM-DD') : null,
        supplier_name: supplier || null,
        notes: notes || null,
      }),
    onSuccess: () => {
      message.success('Updated — Production Planning can see this now');
      setEditing(null);
      qc.invalidateQueries({ queryKey: ['flow-purchase-requests'] });
      qc.invalidateQueries({ queryKey: ['flow-summary'] });
      qc.invalidateQueries({ queryKey: ['flow-enquiry'] });
      qc.invalidateQueries({ queryKey: ['flow-materials'] });
    },
    onError: (e) => message.error(errorMessage(e, 'Could not update this request')),
  });

  const openEditor = (r: PurchaseRequestRow) => {
    setEditing(r);
    setStatus(r.status);
    setExpected(r.expected_date ? dayjs(r.expected_date) : null);
    setSupplier(r.supplier_name || '');
    setNotes(r.notes || '');
  };

  const all = data?.items || [];
  const rows = all.filter((r) => {
    if (filter === 'all') return true;
    if (filter === 'open') return ['pending', 'not_found_yet'].includes(r.status);
    if (filter === 'ordered') return r.status === 'order_placed';
    return r.status === 'material_received';
  });

  const columns = [
    { title: 'Req #', dataIndex: 'id', width: 70 },
    {
      title: 'Material',
      key: 'material',
      render: (_: unknown, r: PurchaseRequestRow) => (
        <div>
          <div style={{ fontWeight: 500 }}>{r.requirement?.material_name}</div>
          <div style={{ fontSize: 12, color: '#8c8c8c' }}>
            need {num(r.requested_quantity)} {r.requirement?.unit || ''} · {num(r.requirement?.available_stock ?? 0)} in stock
          </div>
        </div>
      ),
    },
    {
      title: 'For Job',
      key: 'job',
      render: (_: unknown, r: PurchaseRequestRow) => (
        <div>
          <div>{r.enquiry?.job_name}</div>
          <div style={{ fontSize: 12, color: '#8c8c8c' }}>
            {r.enquiry?.company_name} · enq #{r.enquiry?.enquiry_number}
          </div>
        </div>
      ),
    },
    {
      title: 'Needed By',
      key: 'needed',
      width: 110,
      render: (_: unknown, r: PurchaseRequestRow) => {
        if (!r.enquiry?.delivery_date) return '—';
        const d = dayjs(r.enquiry.delivery_date);
        const soon = d.diff(dayjs(), 'day') <= 7;
        return <span style={{ color: soon ? '#cf1322' : undefined }}>{d.format('DD MMM YY')}</span>;
      },
    },
    {
      title: 'Status',
      key: 'status',
      width: 160,
      render: (_: unknown, r: PurchaseRequestRow) => (
        <Space direction="vertical" size={2}>
          <PurchaseTag status={r.status} />
          {r.expected_date && (
            <span style={{ fontSize: 12, color: '#08979c' }}>
              by {dayjs(r.expected_date).format('DD MMM YY')}
            </span>
          )}
        </Space>
      ),
    },
    { title: 'Supplier', dataIndex: 'supplier_name', width: 150, render: (v: string | null) => v || '—' },
    {
      title: '',
      key: 'actions',
      width: 150,
      render: (_: unknown, r: PurchaseRequestRow) => (
        <Space size={4}>
          <Button size="small" type="primary" icon={<EditOutlined />} onClick={() => openEditor(r)}>
            Update
          </Button>
          <Button size="small" icon={<HistoryOutlined />} onClick={() => setHistoryFor(r)} />
        </Space>
      ),
    },
  ];

  return (
    <div>
      <div style={{ marginBottom: 16 }}>
        <Typography.Title level={4} style={{ margin: 0 }}>Purchasing Requests</Typography.Title>
        <Typography.Text type="secondary">
          Material shortfalls raised by Production Planning. Setting a date tells them when the job can run.
        </Typography.Text>
      </div>

      <Card bodyStyle={{ padding: isMobile ? 12 : 16 }}>
        <Segmented
          style={{ marginBottom: 12 }}
          value={filter}
          onChange={(v) => setFilter(String(v))}
          options={[
            { label: `Open (${all.filter((r) => ['pending', 'not_found_yet'].includes(r.status)).length})`, value: 'open' },
            { label: `Ordered (${all.filter((r) => r.status === 'order_placed').length})`, value: 'ordered' },
            { label: `Received (${all.filter((r) => r.status === 'material_received').length})`, value: 'received' },
            { label: `All (${all.length})`, value: 'all' },
          ]}
        />

        {isMobile ? (
          <List
            loading={isLoading}
            dataSource={rows}
            locale={{ emptyText: <Empty description="Nothing here" /> }}
            renderItem={(r) => (
              <List.Item style={{ padding: 0, border: 'none', marginBottom: 8 }}>
                <Card size="small" style={{ width: '100%' }} hoverable onClick={() => openEditor(r)}>
                  <Space style={{ marginBottom: 4 }} wrap>
                    <b>#{r.id}</b>
                    <PurchaseTag status={r.status} />
                  </Space>
                  <div style={{ fontWeight: 500 }}>{r.requirement?.material_name}</div>
                  <div style={{ fontSize: 13 }}>
                    need {num(r.requested_quantity)} {r.requirement?.unit}
                  </div>
                  <div style={{ fontSize: 12, color: '#8c8c8c' }}>
                    {r.enquiry?.company_name} · {r.enquiry?.job_name}
                  </div>
                </Card>
              </List.Item>
            )}
          />
        ) : (
          <Table
            rowKey="id"
            loading={isLoading}
            dataSource={rows}
            columns={columns}
            scroll={{ x: 1000 }}
            pagination={{ pageSize: 20, showTotal: (t) => `${t} requests` }}
            locale={{ emptyText: <Empty description="No requests in this bucket" /> }}
          />
        )}
      </Card>

      {/* ── Update modal ── */}
      <Modal
        open={!!editing}
        onCancel={() => setEditing(null)}
        onOk={() => updateMut.mutate()}
        okText="Save"
        confirmLoading={updateMut.isPending}
        title={`Update request #${editing?.id} — ${editing?.requirement?.material_name || ''}`}
      >
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 16 }}
          message={
            editing
              ? `${editing.enquiry?.company_name} needs ${num(editing.requested_quantity)} ${editing.requirement?.unit || ''} for "${editing.enquiry?.job_name}".`
              : ''
          }
        />
        <Space direction="vertical" style={{ width: '100%' }} size={12}>
          <div>
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>Status</Typography.Text>
            <Select
              style={{ width: '100%' }}
              value={status}
              onChange={(v) => setStatus(v)}
              options={STATUS_OPTIONS}
            />
          </div>
          <div>
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
              Available by {status === 'order_placed' && <span style={{ color: '#cf1322' }}>*</span>}
            </Typography.Text>
            <DatePicker
              style={{ width: '100%' }}
              value={expected}
              onChange={setExpected}
              format="DD MMM YYYY"
              placeholder="When will it arrive?"
            />
          </div>
          <div>
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>Supplier</Typography.Text>
            <Input value={supplier} onChange={(e) => setSupplier(e.target.value)} placeholder="Who are you buying from?" />
          </div>
          <div>
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>Note</Typography.Text>
            <Input.TextArea rows={3} value={notes} onChange={(e) => setNotes(e.target.value)} />
          </div>
          {status === 'material_received' && (
            <Alert
              type="warning"
              showIcon
              message={`Marking this received adds ${num(editing?.requested_quantity || 0)} ${editing?.requirement?.unit || ''} to stock.`}
            />
          )}
        </Space>
      </Modal>

      {/* ── History ── */}
      <Modal
        open={!!historyFor}
        onCancel={() => setHistoryFor(null)}
        footer={null}
        title={`History — request #${historyFor?.id}`}
      >
        {historyFor && (historyFor.events || []).length > 0 ? (
          <Timeline
            items={historyFor.events.map((e) => ({
              children: (
                <div>
                  <Tag color={PR_META[e.status]?.color}>{PR_META[e.status]?.label || e.status}</Tag>
                  {e.expected_date && (
                    <span style={{ fontSize: 12, marginLeft: 6 }}>by {dayjs(e.expected_date).format('DD MMM YY')}</span>
                  )}
                  {e.note && <div style={{ fontSize: 12, color: '#666' }}>{e.note}</div>}
                  <div style={{ fontSize: 11, color: '#999' }}>
                    {e.actor_role} · {e.created_at ? dayjs(e.created_at).format('DD MMM YY HH:mm') : ''}
                  </div>
                </div>
              ),
            }))}
          />
        ) : (
          <Empty description="No history yet" />
        )}
      </Modal>
    </div>
  );
}
