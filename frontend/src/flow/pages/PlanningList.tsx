import { useState } from 'react';
import { Card, Table, Typography, Select, Space, Tag, Button, Empty, Grid, List, Progress } from 'antd';
import { ArrowRightOutlined } from '@ant-design/icons';
import { useNavigate } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import dayjs from 'dayjs';
import { enquiriesApi } from '../api.endpoints';
import { EnquiryTag } from '../statusTags';
import type { SalesEnquiry } from '../types';

export default function PlanningList() {
  const navigate = useNavigate();
  const [status, setStatus] = useState<string | undefined>();
  const isMobile = !Grid.useBreakpoint().md;

  const { data, isLoading } = useQuery({
    queryKey: ['flow-enquiries', 'planning', status],
    queryFn: () => enquiriesApi.list({ status }),
    refetchInterval: 20000,
  });

  const rows = data?.items || [];

  const progressOf = (r: SalesEnquiry) =>
    r.readiness.total_requirements
      ? Math.round((r.readiness.fulfilled_requirements / r.readiness.total_requirements) * 100)
      : 0;

  const columns = [
    { title: 'Enq #', dataIndex: 'enquiry_number', width: 80 },
    {
      title: 'Customer',
      key: 'customer',
      render: (_: unknown, r: SalesEnquiry) => (
        <div>
          <div style={{ fontWeight: 500 }}>{r.company_name}</div>
          <div style={{ fontSize: 12, color: '#8c8c8c' }}>{r.customer_name}</div>
        </div>
      ),
    },
    { title: 'Job', dataIndex: 'job_name' },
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
      render: (v: string | null) => {
        if (!v) return '—';
        const late = dayjs(v).isBefore(dayjs(), 'day');
        return <span style={{ color: late ? '#cf1322' : undefined }}>{dayjs(v).format('DD MMM YY')}</span>;
      },
    },
    { title: 'Status', key: 'st', width: 130, render: (_: unknown, r: SalesEnquiry) => <EnquiryTag status={r.status} /> },
    {
      title: 'Materials sourced',
      key: 'mat',
      width: 190,
      render: (_: unknown, r: SalesEnquiry) =>
        r.readiness.total_requirements === 0 ? (
          <Tag>Not planned yet</Tag>
        ) : (
          <Space direction="vertical" size={0} style={{ width: '100%' }}>
            <Progress
              percent={progressOf(r)}
              size="small"
              status={progressOf(r) === 100 ? 'success' : 'active'}
            />
            <span style={{ fontSize: 12, color: '#8c8c8c' }}>
              {r.readiness.fulfilled_requirements}/{r.readiness.total_requirements} in stock
              {r.readiness.awaiting_purchasing > 0 && ` · ${r.readiness.awaiting_purchasing} with Purchasing`}
            </span>
          </Space>
        ),
    },
    {
      title: 'Outcome',
      key: 'out',
      width: 140,
      render: (_: unknown, r: SalesEnquiry) =>
        r.print_job_number ? (
          <Tag color="green">Job #{r.print_job_number}</Tag>
        ) : r.readiness.can_create_job ? (
          <Tag color="gold">Ready for job</Tag>
        ) : r.order_number ? (
          <Tag color="blue">Order #{r.order_number}</Tag>
        ) : (
          <span style={{ color: '#bbb' }}>—</span>
        ),
    },
    {
      title: '',
      key: 'go',
      width: 90,
      render: (_: unknown, r: SalesEnquiry) => (
        <Button type="primary" size="small" onClick={() => navigate(`/flow/planning/${r.id}`)}>
          Open <ArrowRightOutlined />
        </Button>
      ),
    },
  ];

  return (
    <div>
      <div style={{ marginBottom: 16 }}>
        <Typography.Title level={4} style={{ margin: 0 }}>Production Planning</Typography.Title>
        <Typography.Text type="secondary">
          Work out what each job needs, sort out what is short, then approve it.
        </Typography.Text>
      </div>

      <Card bodyStyle={{ padding: isMobile ? 12 : 16 }}>
        <Space style={{ marginBottom: 12 }} wrap>
          <Select
            placeholder="All statuses"
            allowClear
            style={{ width: 200 }}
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
            locale={{ emptyText: <Empty description="Nothing to plan" /> }}
            renderItem={(r) => (
              <List.Item style={{ padding: 0, border: 'none', marginBottom: 8 }}>
                <Card size="small" style={{ width: '100%' }} hoverable
                      onClick={() => navigate(`/flow/planning/${r.id}`)}>
                  <Space style={{ marginBottom: 4 }} wrap>
                    <b>#{r.enquiry_number}</b>
                    <EnquiryTag status={r.status} />
                    {r.readiness.can_create_job && <Tag color="gold">Ready</Tag>}
                  </Space>
                  <div style={{ fontWeight: 500 }}>{r.company_name}</div>
                  <div style={{ fontSize: 13 }}>{r.job_name} · {r.quantity.toLocaleString('en-IN')} pcs</div>
                  {r.readiness.total_requirements > 0 && (
                    <Progress percent={progressOf(r)} size="small" style={{ marginTop: 6 }} />
                  )}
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
            scroll={{ x: 1200 }}
            pagination={{ pageSize: 20, showTotal: (t) => `${t} enquiries` }}
            locale={{ emptyText: <Empty description="Nothing to plan yet" /> }}
          />
        )}
      </Card>
    </div>
  );
}
