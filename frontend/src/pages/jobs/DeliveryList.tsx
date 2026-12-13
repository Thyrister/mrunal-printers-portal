import { useState } from 'react';
import { Table, Button, Card, Input, Typography, Popconfirm, Space, List, Tag, Grid, message } from 'antd';
import { CarOutlined, EyeOutlined, SearchOutlined } from '@ant-design/icons';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';
import dayjs from 'dayjs';
import { jobsApi } from '../../api/jobs';
import { useAuth } from '../../context/AuthContext';
import type { PrintJob } from '../../types';

const fmtDate = (d?: string | null) => (d ? dayjs(d).format('DD MMM YYYY') : '—');
const fmtQty = (n?: number | null) => (n == null ? '—' : n.toLocaleString('en-IN'));

/** The quantity going out: what Final Cutting produced, else the ordered quantity. */
const deliveryQty = (j: PrintJob) => j.ready_qty || j.quantity;

/**
 * Job cards whose production is complete and are waiting to be delivered. Marking
 * one delivered takes it off this list.
 */
export default function DeliveryList() {
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState('');
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const isMobile = !Grid.useBreakpoint().md;
  const { can } = useAuth();
  const canDeliver = can('jobs.manage');

  const { data, isLoading } = useQuery({
    queryKey: ['jobs', 'delivery', page, search],
    queryFn: () => jobsApi.list({ page, page_size: 20, search, status: 'printed' }),
  });

  const deliverMut = useMutation({
    mutationFn: (id: number) => jobsApi.updateStatus(id, 'delivered'),
    onSuccess: (job) => {
      message.success(`Job card #${job.job_number} marked as delivered`);
      queryClient.invalidateQueries({ queryKey: ['jobs'] });
      queryClient.invalidateQueries({ queryKey: ['job'] });
      queryClient.invalidateQueries({ queryKey: ['job-stages'] });
      queryClient.invalidateQueries({ queryKey: ['orders'] });
      queryClient.invalidateQueries({ queryKey: ['order'] });
    },
    onError: (e: any) => message.error(e.response?.data?.detail || 'Failed to mark as delivered'),
  });

  const deliverButton = (j: PrintJob) =>
    canDeliver && (
      <Popconfirm
        title={`Mark job card #${j.job_number} as delivered?`}
        description="It will be removed from this list."
        okText="Delivered"
        onConfirm={() => deliverMut.mutate(j.id)}
      >
        <Button type="primary" size="small" icon={<CarOutlined />} loading={deliverMut.isPending && deliverMut.variables === j.id}>
          Mark Delivered
        </Button>
      </Popconfirm>
    );

  const columns = [
    { title: 'Job #', dataIndex: 'job_number', width: 80 },
    {
      title: 'Order #',
      dataIndex: 'order_number',
      width: 90,
      render: (v: number | null) => (v ? `#${v}` : '—'),
    },
    { title: 'Party', dataIndex: 'party_name', ellipsis: true },
    { title: 'Job', dataIndex: 'job_name', ellipsis: true },
    { title: 'Qty', key: 'qty', width: 90, align: 'right' as const, render: (_: unknown, j: PrintJob) => fmtQty(deliveryQty(j)) },
    {
      title: 'Transport',
      key: 'transport',
      ellipsis: true,
      render: (_: unknown, j: PrintJob) => [j.transporter, j.tempo].filter(Boolean).join(' / ') || '—',
    },
    { title: 'Deliver By', dataIndex: 'delivery_date', width: 120, render: fmtDate },
    {
      title: 'Actions',
      key: 'actions',
      width: 230,
      render: (_: unknown, j: PrintJob) => (
        <Space size="small" wrap>
          <Button size="small" icon={<EyeOutlined />} onClick={() => navigate(`/jobs/${j.id}/view`)}>View</Button>
          {deliverButton(j)}
        </Space>
      ),
    },
  ];

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16, flexWrap: 'wrap', gap: 8 }}>
        <Typography.Title level={4} style={{ margin: 0 }}>Delivery</Typography.Title>
        <Typography.Text type="secondary">Completed job cards waiting to be delivered</Typography.Text>
      </div>
      <Card bodyStyle={{ padding: isMobile ? 12 : 0 }}>
        <div style={{ padding: isMobile ? '0 0 12px' : '16px 16px 0' }}>
          <Input
            allowClear
            prefix={<SearchOutlined />}
            placeholder="Search party or job name"
            style={{ maxWidth: 360 }}
            onChange={(e) => { setSearch(e.target.value); setPage(1); }}
          />
        </div>
        {isMobile ? (
          <List
            loading={isLoading}
            dataSource={data?.items || []}
            locale={{ emptyText: 'Nothing is waiting for delivery' }}
            pagination={{ current: page, total: data?.total || 0, pageSize: 20, onChange: setPage, simple: true, showSizeChanger: false, align: 'center' }}
            renderItem={(j: PrintJob) => (
              <List.Item style={{ padding: 0, border: 'none', marginBottom: 8 }}>
                <Card size="small" style={{ width: '100%' }} bodyStyle={{ padding: 12 }}>
                  <Space direction="vertical" size={4} style={{ width: '100%' }}>
                    <Space wrap>
                      <Typography.Text strong>Job #{j.job_number}</Typography.Text>
                      <Tag color="success">Ready to deliver</Tag>
                    </Space>
                    <div>{j.party_name}</div>
                    <div style={{ color: '#8c8c8c' }}>{j.job_name} • Qty {fmtQty(deliveryQty(j))}</div>
                    <div style={{ color: '#8c8c8c' }}>Deliver by {fmtDate(j.delivery_date)}</div>
                    <Space wrap>
                      <Button size="small" icon={<EyeOutlined />} onClick={() => navigate(`/jobs/${j.id}/view`)}>View</Button>
                      {deliverButton(j)}
                    </Space>
                  </Space>
                </Card>
              </List.Item>
            )}
          />
        ) : (
          <Table
            rowKey="id"
            dataSource={data?.items || []}
            columns={columns}
            loading={isLoading}
            locale={{ emptyText: 'Nothing is waiting for delivery' }}
            pagination={{ current: page, total: data?.total || 0, pageSize: 20, onChange: setPage, showTotal: (t) => `${t} waiting for delivery` }}
            style={{ marginTop: 8 }}
          />
        )}
      </Card>
    </div>
  );
}
