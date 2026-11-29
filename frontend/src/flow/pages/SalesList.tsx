import { useState } from 'react';
import {
  Card, Table, Button, Typography, Input, Select, Space, Tag, Empty, List, Grid, message, Popconfirm,
} from 'antd';
import { PlusOutlined, DeleteOutlined, EditOutlined } from '@ant-design/icons';
import { useNavigate } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import dayjs from 'dayjs';
import { enquiriesApi } from '../api.endpoints';
import { errorMessage } from '../api';
import { EnquiryTag, SourcedLabel } from '../statusTags';
import type { SalesEnquiry } from '../types';

export default function SalesList() {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [search, setSearch] = useState('');
  const [status, setStatus] = useState<string | undefined>();
  const isMobile = !Grid.useBreakpoint().md;

  const { data, isLoading } = useQuery({
    queryKey: ['flow-enquiries', search, status],
    queryFn: () => enquiriesApi.list({ search, status }),
  });

  const removeMut = useMutation({
    mutationFn: enquiriesApi.remove,
    onSuccess: () => {
      message.success('Enquiry deleted');
      qc.invalidateQueries({ queryKey: ['flow-enquiries'] });
      qc.invalidateQueries({ queryKey: ['flow-summary'] });
    },
    onError: (e) => message.error(errorMessage(e, 'Could not delete this enquiry')),
  });

  const rows = data?.items || [];

  const columns = [
    { title: 'Enq #', dataIndex: 'enquiry_number', width: 80 },
    {
      title: 'Customer',
      key: 'customer',
      render: (_: unknown, r: SalesEnquiry) => (
        <div>
          <div style={{ fontWeight: 500 }}>{r.customer_name}</div>
          <div style={{ fontSize: 12, color: '#8c8c8c' }}>{r.company_name}</div>
        </div>
      ),
    },
    { title: 'Job', dataIndex: 'job_name' },
    { title: 'Size', dataIndex: 'size', width: 100 },
    {
      title: 'Qty',
      dataIndex: 'quantity',
      width: 90,
      align: 'right' as const,
      render: (v: number) => v.toLocaleString('en-IN'),
    },
    {
      title: 'Delivery',
      dataIndex: 'delivery_date',
      width: 110,
      render: (v: string | null) => (v ? dayjs(v).format('DD MMM YY') : '—'),
    },
    {
      title: 'Status',
      key: 'status',
      width: 130,
      render: (_: unknown, r: SalesEnquiry) => <EnquiryTag status={r.status} />,
    },
    {
      title: 'Materials',
      key: 'materials',
      width: 130,
      render: (_: unknown, r: SalesEnquiry) => (
        <SourcedLabel
          done={r.readiness.fulfilled_requirements}
          total={r.readiness.total_requirements}
        />
      ),
    },
    {
      title: 'Outcome',
      key: 'outcome',
      width: 150,
      render: (_: unknown, r: SalesEnquiry) => (
        <Space direction="vertical" size={2}>
          {r.order_number ? <Tag color="blue">Order #{r.order_number}</Tag> : null}
          {r.print_job_number ? <Tag color="green">Job #{r.print_job_number}</Tag> : null}
          {!r.order_number && !r.print_job_number ? <span style={{ color: '#bbb' }}>—</span> : null}
        </Space>
      ),
    },
    {
      title: '',
      key: 'actions',
      width: 110,
      render: (_: unknown, r: SalesEnquiry) => (
        <Space size={4}>
          <Button
            size="small"
            icon={<EditOutlined />}
            disabled={r.status === 'approved'}
            onClick={() => navigate(`/flow/sales/${r.id}/edit`)}
          />
          <Popconfirm
            title="Delete this enquiry?"
            onConfirm={() => removeMut.mutate(r.id)}
            disabled={!!r.order_id}
          >
            <Button size="small" danger icon={<DeleteOutlined />} disabled={!!r.order_id} />
          </Popconfirm>
        </Space>
      ),
    },
  ];

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16, gap: 8, flexWrap: 'wrap' }}>
        <div>
          <Typography.Title level={4} style={{ margin: 0 }}>Sales Enquiries</Typography.Title>
          <Typography.Text type="secondary">
            Capture the job. Production Planning picks it up from here.
          </Typography.Text>
        </div>
        <Button type="primary" icon={<PlusOutlined />} onClick={() => navigate('/flow/sales/new')}>
          New Enquiry
        </Button>
      </div>

      <Card bodyStyle={{ padding: isMobile ? 12 : 16 }}>
        <Space style={{ marginBottom: 12 }} wrap>
          <Input.Search
            placeholder="Search customer, company or job"
            allowClear
            onSearch={setSearch}
            style={{ width: isMobile ? '100%' : 320 }}
          />
          <Select
            placeholder="All statuses"
            allowClear
            style={{ width: 180 }}
            onChange={setStatus}
            options={[
              { label: 'Submitted', value: 'submitted' },
              { label: 'Under Review', value: 'under_review' },
              { label: 'Approved', value: 'approved' },
              { label: 'Rejected', value: 'rejected' },
            ]}
          />
        </Space>

        {isMobile ? (
          <List
            loading={isLoading}
            dataSource={rows}
            locale={{ emptyText: <Empty description="No enquiries yet" /> }}
            renderItem={(r) => (
              <List.Item style={{ padding: 0, border: 'none', marginBottom: 8 }}>
                <Card size="small" style={{ width: '100%' }} hoverable
                      onClick={() => navigate(`/flow/sales/${r.id}/edit`)}>
                  <Space style={{ marginBottom: 4 }} wrap>
                    <b>#{r.enquiry_number}</b>
                    <EnquiryTag status={r.status} />
                  </Space>
                  <div style={{ fontWeight: 500 }}>{r.customer_name}</div>
                  <div style={{ fontSize: 12, color: '#8c8c8c' }}>{r.company_name}</div>
                  <div style={{ fontSize: 13, marginTop: 4 }}>
                    {r.job_name} · {r.size} · {r.quantity.toLocaleString('en-IN')} pcs
                  </div>
                  <div style={{ marginTop: 6 }}>
                    <SourcedLabel done={r.readiness.fulfilled_requirements} total={r.readiness.total_requirements} />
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
            scroll={{ x: 1150 }}
            pagination={{ pageSize: 20, showTotal: (t) => `${t} enquiries` }}
            locale={{ emptyText: <Empty description="No enquiries yet — create the first one" /> }}
          />
        )}
      </Card>
    </div>
  );
}
