import { useState } from 'react';
import { Table, Button, Input, Card, Typography, Space, Select, Tag, message, Tooltip, Progress, Grid, List, Tabs, Badge, Empty } from 'antd';
import { PlusOutlined, SearchOutlined, EditOutlined, EyeOutlined, FilePdfOutlined, PlayCircleOutlined, CarOutlined, CloseCircleOutlined } from '@ant-design/icons';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';
import { jobsApi } from '../../api/jobs';
import type { PrintJob } from '../../types';
import { SECTION_LABELS, activeSections } from '../../constants/productionSections';

const stageLabel = (stage?: string | null) => (stage === 'done' ? 'All stages done' : stage ? SECTION_LABELS[stage] ?? stage : '—');
import { useAuth } from '../../context/AuthContext';
import dayjs from 'dayjs';

function getProgress(j: PrintJob): { completed: number; total: number; current: string | null } {
  // Only the sections this job card goes through count towards its progress.
  const sections = activeSections(j).map((s) => ({
    key: `${s}_status` as keyof PrintJob,
    label: SECTION_LABELS[s],
  }));
  let completed = 0;
  let current: string | null = null;
  for (const sec of sections) {
    const s = j[sec.key] as string | undefined;
    if (s === 'completed') completed += 1;
    else if (s === 'in_progress' && !current) current = sec.label;
  }
  if (!current && completed < sections.length) {
    const next = sections.find((sec) => (j[sec.key] as string) !== 'completed');
    if (next) current = next.label;
  }
  return { completed, total: sections.length, current };
}

const statusConfig: Record<string, { color: string; label: string }> = {
  created: { color: 'default', label: 'Created' },
  in_production: { color: 'processing', label: 'In Production' },
  printed: { color: 'success', label: 'Printed' },
  delivered: { color: 'cyan', label: 'Delivered' },
  cancelled: { color: 'error', label: 'Cancelled' },
};

const nextStatus: Record<string, { status: string; icon: React.ReactNode; label: string; color?: string }[]> = {
  created: [
    { status: 'in_production', icon: <PlayCircleOutlined />, label: 'Start' },
    { status: 'cancelled', icon: <CloseCircleOutlined />, label: 'Cancel' },
  ],
  in_production: [
    // 'Printed' is no longer settable directly from the table — it auto-flips
    // to PRINTED when Transport section is marked completed inside the job.
    { status: 'cancelled', icon: <CloseCircleOutlined />, label: 'Cancel' },
  ],
  printed: [
    { status: 'delivered', icon: <CarOutlined />, label: 'Deliver' },
  ],
};

export default function JobList() {
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState<string | undefined>();
  const [stageFilter, setStageFilter] = useState<string>('all');
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const screens = Grid.useBreakpoint();
  const isMobile = !screens.md;
  const { can } = useAuth();
  // Without "see every job card" a user works only on the job cards waiting at their
  // production stages. Creating job cards and changing a job card's overall status
  // is a separate permission.
  const isOperator = !can('jobs.view_all');
  const canManageJobs = can('jobs.manage');
  const canCancelJobs = can('records.cancel');
  const canCreateJob = canManageJobs;

  const { data: stageSummary } = useQuery({
    queryKey: ['job-stages'],
    queryFn: jobsApi.stages,
    refetchInterval: 30_000,
  });
  const stageTabs = stageSummary?.stages ?? [];
  const noStagesAssigned = isOperator && !!stageSummary && stageTabs.length === 0;

  // An operator with a single stage goes straight to it.
  const onlyStage = isOperator && stageTabs.length === 1 ? stageTabs[0].stage : undefined;
  const activeStage = onlyStage ?? stageFilter;

  const { data, isLoading } = useQuery({
    queryKey: ['jobs', page, search, statusFilter, activeStage],
    queryFn: () => jobsApi.list({
      page,
      page_size: 20,
      search,
      status: statusFilter,
      stage: activeStage === 'all' ? undefined : activeStage,
    }),
    enabled: !noStagesAssigned,
    refetchInterval: isOperator ? 30_000 : false,
  });

  const statusMut = useMutation({
    mutationFn: ({ id, status }: { id: number; status: string }) => jobsApi.updateStatus(id, status),
    onSuccess: () => {
      message.success('Status updated');
      queryClient.invalidateQueries({ queryKey: ['jobs'] });
      queryClient.invalidateQueries({ queryKey: ['job-stages'] });
      queryClient.invalidateQueries({ queryKey: ['job'] });
      queryClient.invalidateQueries({ queryKey: ['orders'] });
      queryClient.invalidateQueries({ queryKey: ['order'] });
    },
    onError: (e: any) => message.error(e.response?.data?.detail || 'Failed'),
  });

  const downloadPdf = async (id: number, jobNum: number) => {
    try {
      const blob = await jobsApi.downloadPdf(id);
      const url = URL.createObjectURL(new Blob([blob], { type: 'application/pdf' }));
      const a = document.createElement('a');
      a.href = url;
      a.download = `JobCard_${jobNum}.pdf`;
      a.click();
      URL.revokeObjectURL(url);
    } catch {
      message.error('Failed to download PDF');
    }
  };

  const columns = [
    { title: 'Job #', dataIndex: 'job_number', width: 80 },
    {
      title: 'Order #',
      dataIndex: 'order_number',
      width: 90,
      render: (v: number | null) => v ? `#${v}` : '—',
    },
    { title: 'Party', dataIndex: 'party_name', ellipsis: true },
    { title: 'Job', dataIndex: 'job_name', ellipsis: true },
    { title: 'Qty', dataIndex: 'quantity', width: 70, align: 'right' as const },
    {
      title: 'Delivery',
      dataIndex: 'delivery_date',
      width: 110,
      render: (d: string | null) => {
        if (!d) return '—';
        const isOverdue = dayjs(d).isBefore(dayjs()) && !['delivered', 'cancelled', 'printed'].includes('');
        return <span style={{ color: isOverdue ? '#ff4d4f' : undefined }}>{dayjs(d).format('DD MMM YY')}</span>;
      },
    },
    {
      title: 'Status',
      dataIndex: 'status',
      width: 170,
      render: (s: string, r: PrintJob) => {
        // While the job is in production, show the actual section currently in progress.
        if (s === 'in_production') {
          const p = getProgress(r);
          if (p.current) {
            return <Tag color="processing">{p.current} in Progress</Tag>;
          }
        }
        const cfg = statusConfig[s] || { color: 'default', label: s };
        return <Tag color={cfg.color}>{cfg.label}</Tag>;
      },
    },
    {
      title: 'At stage',
      dataIndex: 'current_stage',
      width: 130,
      render: (st: string | null) => (st ? <Tag color={st === 'done' ? 'success' : 'blue'}>{stageLabel(st)}</Tag> : '—'),
    },
    {
      title: 'Progress',
      key: 'progress',
      width: 180,
      render: (_: unknown, r: PrintJob) => {
        const p = getProgress(r);
        const pct = Math.round((p.completed / p.total) * 100);
        return (
          <Tooltip title={p.current ? `Current: ${p.current} (${p.completed}/${p.total})` : `${p.completed}/${p.total} sections completed`}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <Progress percent={pct} size="small" style={{ flex: 1, marginBottom: 0 }} showInfo={false} />
              <span style={{ fontSize: 12, color: '#666', whiteSpace: 'nowrap' }}>
                {p.completed}/{p.total}
              </span>
            </div>
          </Tooltip>
        );
      },
    },
    {
      title: 'Actions',
      key: 'actions',
      width: 220,
      render: (_: unknown, r: PrintJob) => (
        <Space size="small" wrap>
          {['created', 'in_production'].includes(r.status) && (
            <Tooltip title="Edit">
              <Button size="small" type="text" icon={<EditOutlined />} onClick={() => navigate(`/jobs/${r.id}/edit`)} />
            </Tooltip>
          )}
          {['printed', 'delivered', 'cancelled'].includes(r.status) && (
            <Tooltip title="View (read-only)">
              <Button size="small" type="text" icon={<EyeOutlined />} onClick={() => navigate(`/jobs/${r.id}/view`)} />
            </Tooltip>
          )}
          <Tooltip title="Download PDF">
            <Button size="small" type="text" icon={<FilePdfOutlined />} onClick={() => downloadPdf(r.id, r.job_number)} />
          </Tooltip>
          {(!canManageJobs ? [] : nextStatus[r.status] || []).filter((ns) => ns.status !== 'cancelled' || canCancelJobs).map((ns) => (
            <Button
              key={ns.status}
              size="small"
              type={ns.status === 'cancelled' ? 'default' : 'primary'}
              danger={ns.status === 'cancelled'}
              icon={ns.icon}
              onClick={() => statusMut.mutate({ id: r.id, status: ns.status })}
            >
              {ns.label}
            </Button>
          ))}
        </Space>
      ),
    },
  ];

  return (
    <div>
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: isMobile ? 'stretch' : 'center',
          marginBottom: 16,
          gap: 8,
          flexDirection: isMobile ? 'column' : 'row',
        }}
      >
        <Typography.Title level={4} style={{ margin: 0 }}>{isOperator ? 'My Job Cards' : 'Job Card'}</Typography.Title>
        {canCreateJob && (
          <Button type="primary" icon={<PlusOutlined />} onClick={() => navigate('/jobs/new')} block={isMobile}>
            New Job Card
          </Button>
        )}
      </div>
      {noStagesAssigned && (
        <Card>
          <Empty description="No production stages are assigned to you yet. Ask an admin to assign your stages in Settings." />
        </Card>
      )}
      {!noStagesAssigned && (
      <Card bodyStyle={{ padding: 0 }}>
        {stageTabs.length > 0 && !onlyStage && (
          <Tabs
            activeKey={stageFilter}
            onChange={(k) => { setStageFilter(k); setPage(1); }}
            style={{ padding: '0 16px' }}
            items={[
              {
                key: 'all',
                label: (
                  <span>
                    {isOperator ? 'All my stages' : 'All stages'}{' '}
                    <Badge count={stageTabs.reduce((n, t) => n + (t.stage === 'done' ? 0 : t.count), 0)} showZero color="#8c8c8c" />
                  </span>
                ),
              },
              ...stageTabs.map((t) => ({
                key: t.stage,
                label: (
                  <span>
                    {stageLabel(t.stage)} <Badge count={t.count} showZero color={t.count ? '#1677ff' : '#d9d9d9'} />
                  </span>
                ),
              })),
            ]}
          />
        )}
        {onlyStage && (
          <div style={{ padding: '12px 16px 0' }}>
            <Typography.Text type="secondary">Job cards waiting at </Typography.Text>
            <Tag color="blue">{stageLabel(onlyStage)}</Tag>
          </div>
        )}
        <div
          style={{
            padding: '16px 16px 0',
            display: 'flex',
            gap: 8,
            flexDirection: isMobile ? 'column' : 'row',
          }}
        >
          <Input
            placeholder="Search jobs..."
            prefix={<SearchOutlined />}
            allowClear
            value={search}
            onChange={(e) => { setSearch(e.target.value); setPage(1); }}
            style={{ maxWidth: isMobile ? '100%' : 260 }}
          />
          {!isOperator && (
            <Select
              placeholder="All Statuses"
              allowClear
              onChange={(v) => { setStatusFilter(v); setPage(1); }}
              style={{ width: isMobile ? '100%' : 160 }}
              options={Object.entries(statusConfig).map(([k, v]) => ({ label: v.label, value: k }))}
            />
          )}
        </div>
        {isMobile ? (
          <List
            style={{ padding: 12 }}
            loading={isLoading}
            dataSource={data?.items || []}
            renderItem={(r: PrintJob) => {
              const p = getProgress(r);
              const pct = Math.round((p.completed / p.total) * 100);
              const cfg = statusConfig[r.status] || { color: 'default', label: r.status };
              const canEdit = ['created', 'in_production'].includes(r.status);
              return (
                <List.Item style={{ padding: 0, border: 'none', marginBottom: 8 }}>
                  <Card
                    size="small"
                    style={{ width: '100%' }}
                    bodyStyle={{ padding: 12 }}
                    hoverable
                    onClick={() => navigate(canEdit ? `/jobs/${r.id}/edit` : `/jobs/${r.id}/view`)}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                      <div style={{ minWidth: 0, flex: 1 }}>
                        <Typography.Text strong>#{r.job_number}</Typography.Text>
                        {r.order_number ? (
                          <Typography.Text type="secondary" style={{ marginLeft: 8 }}>
                            Order #{r.order_number}
                          </Typography.Text>
                        ) : null}
                        <div style={{ marginTop: 4, fontSize: 13, overflow: 'hidden', textOverflow: 'ellipsis' }}>
                          {r.party_name}
                        </div>
                        <div style={{ fontSize: 12, color: '#666', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                          {r.job_name}
                        </div>
                      </div>
                      <div style={{ textAlign: 'right' }}>
                        <Tag color={cfg.color}>
                          {r.status === 'in_production' && p.current ? `${p.current}` : cfg.label}
                        </Tag>
                        <div style={{ fontSize: 11, color: '#999', marginTop: 4 }}>
                          {r.delivery_date ? dayjs(r.delivery_date).format('DD MMM YY') : '—'}
                        </div>
                      </div>
                    </div>
                    <div style={{ marginTop: 8, display: 'flex', alignItems: 'center', gap: 8 }}>
                      <Progress percent={pct} size="small" style={{ flex: 1, marginBottom: 0 }} showInfo={false} />
                      <span style={{ fontSize: 12, color: '#666' }}>{p.completed}/{p.total}</span>
                    </div>
                    <div
                      style={{ marginTop: 8, display: 'flex', gap: 6, flexWrap: 'wrap' }}
                      onClick={(e) => e.stopPropagation()}
                    >
                      <Button size="small" icon={<FilePdfOutlined />} onClick={() => downloadPdf(r.id, r.job_number)}>
                        PDF
                      </Button>
                      {(!canManageJobs ? [] : nextStatus[r.status] || []).filter((ns) => ns.status !== 'cancelled' || canCancelJobs).map((ns) => (
                        <Button
                          key={ns.status}
                          size="small"
                          type={ns.status === 'cancelled' ? 'default' : 'primary'}
                          danger={ns.status === 'cancelled'}
                          icon={ns.icon}
                          onClick={() => statusMut.mutate({ id: r.id, status: ns.status })}
                        >
                          {ns.label}
                        </Button>
                      ))}
                    </div>
                  </Card>
                </List.Item>
              );
            }}
            pagination={{
              current: page,
              total: data?.total || 0,
              pageSize: 20,
              onChange: setPage,
              showSizeChanger: false,
              size: 'small',
            }}
          />
        ) : (
          <Table
            dataSource={data?.items || []}
            columns={columns}
            rowKey="id"
            loading={isLoading}
            pagination={{
              current: page,
              total: data?.total || 0,
              pageSize: 20,
              onChange: setPage,
              showTotal: (t) => `${t} jobs`,
            }}
            style={{ marginTop: 8 }}
            scroll={{ x: 1200 }}
          />
        )}
      </Card>
      )}
    </div>
  );
}
