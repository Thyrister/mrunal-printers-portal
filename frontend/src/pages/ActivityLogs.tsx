import { useState, useMemo } from 'react';
import {
  Card,
  Table,
  Tag,
  Input,
  Select,
  DatePicker,
  Row,
  Col,
  Typography,
  Button,
  Space,
  Drawer,
  Descriptions,
  Tooltip,
  Avatar,
  Empty,
  List,
  Grid,
  Pagination,
} from 'antd';
import {
  ReloadOutlined,
  HistoryOutlined,
  UserOutlined,
  DesktopOutlined,
  GlobalOutlined,
  EyeOutlined,
  ClearOutlined,
  LoginOutlined,
  WarningOutlined,
  DeleteOutlined,
  PlusCircleOutlined,
  EditOutlined,
  LogoutOutlined,
} from '@ant-design/icons';
import { useQuery } from '@tanstack/react-query';
import dayjs, { Dayjs } from 'dayjs';
import {
  activityLogsApi,
  type ActivityLog,
  type ActivityLogFilters,
} from '../api/activityLogs';

const { RangePicker } = DatePicker;
const { useBreakpoint } = Grid;

const ACTION_META: Record<
  string,
  { color: string; bg: string; icon: React.ReactNode; label: string }
> = {
  CREATE: { color: '#389e0d', bg: '#f6ffed', icon: <PlusCircleOutlined />, label: 'Create' },
  UPDATE: { color: '#1890ff', bg: '#e6f7ff', icon: <EditOutlined />, label: 'Update' },
  DELETE: { color: '#cf1322', bg: '#fff1f0', icon: <DeleteOutlined />, label: 'Delete' },
  LOGIN: { color: '#08979c', bg: '#e6fffb', icon: <LoginOutlined />, label: 'Login' },
  LOGOUT: { color: '#595959', bg: '#fafafa', icon: <LogoutOutlined />, label: 'Logout' },
  LOGIN_FAILED: { color: '#d4380d', bg: '#fff2e8', icon: <WarningOutlined />, label: 'Login Failed' },
};

const ACTION_OPTIONS = [
  { value: 'CREATE', label: 'Create' },
  { value: 'UPDATE', label: 'Update' },
  { value: 'DELETE', label: 'Delete' },
  { value: 'LOGIN', label: 'Login' },
  { value: 'LOGOUT', label: 'Logout' },
  { value: 'LOGIN_FAILED', label: 'Login Failed' },
];

function ActionBadge({ action }: { action: string }) {
  const meta = ACTION_META[action] || {
    color: '#595959',
    bg: '#fafafa',
    icon: null,
    label: action,
  };
  return (
    <span
      style={{
        display: 'inline-flex',
        alignItems: 'center',
        gap: 6,
        padding: '2px 10px',
        borderRadius: 12,
        background: meta.bg,
        color: meta.color,
        fontSize: 12,
        fontWeight: 600,
        border: `1px solid ${meta.color}22`,
      }}
    >
      {meta.icon}
      {meta.label}
    </span>
  );
}

function StatCard({
  title,
  value,
  icon,
  color,
}: {
  title: string;
  value: number | string;
  icon: React.ReactNode;
  color: string;
}) {
  return (
    <Card size="small" bordered={false} style={{ background: '#fff', boxShadow: '0 1px 2px rgba(0,0,0,0.04)' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 14 }}>
        <div
          style={{
            width: 44,
            height: 44,
            borderRadius: 10,
            background: `${color}15`,
            color,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            fontSize: 20,
          }}
        >
          {icon}
        </div>
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ color: '#8c8c8c', fontSize: 12, fontWeight: 500 }}>{title}</div>
          <div style={{ fontSize: 22, fontWeight: 600, lineHeight: 1.2, marginTop: 2 }}>
            {value}
          </div>
        </div>
      </div>
    </Card>
  );
}

function userInitials(email?: string | null) {
  if (!email) return '?';
  const name = email.split('@')[0];
  return name.slice(0, 2).toUpperCase();
}

function avatarColor(seed?: string | null) {
  const colors = ['#1890ff', '#722ed1', '#13c2c2', '#52c41a', '#fa8c16', '#eb2f96', '#2f54eb'];
  if (!seed) return colors[0];
  let h = 0;
  for (let i = 0; i < seed.length; i++) h = (h * 31 + seed.charCodeAt(i)) | 0;
  return colors[Math.abs(h) % colors.length];
}

export default function ActivityLogs() {
  const screens = useBreakpoint();
  const isMobile = !screens.md;
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(25);
  const [filters, setFilters] = useState<{
    action?: string;
    table_name?: string;
    user_email?: string;
    search?: string;
    range?: [Dayjs, Dayjs] | null;
  }>({});
  const [selected, setSelected] = useState<ActivityLog | null>(null);

  const queryFilters: ActivityLogFilters = useMemo(
    () => ({
      page,
      page_size: pageSize,
      action: filters.action,
      table_name: filters.table_name,
      user_email: filters.user_email || undefined,
      search: filters.search || undefined,
      date_from: filters.range?.[0]?.toISOString(),
      date_to: filters.range?.[1]?.toISOString(),
    }),
    [page, pageSize, filters],
  );

  const { data, isFetching, refetch } = useQuery({
    queryKey: ['activity-logs', queryFilters],
    queryFn: () => activityLogsApi.list(queryFilters),
    staleTime: 5_000,
  });

  const { data: stats } = useQuery({
    queryKey: ['activity-logs-stats'],
    queryFn: activityLogsApi.stats,
    staleTime: 30_000,
  });

  const { data: entityTypes } = useQuery({
    queryKey: ['activity-logs-entity-types'],
    queryFn: activityLogsApi.entityTypes,
    staleTime: 5 * 60_000,
  });

  const clearFilters = () => {
    setFilters({});
    setPage(1);
  };

  const totalEvents = data?.total ?? 0;
  const loginCount = stats?.by_action.find((x) => x.action === 'LOGIN')?.count || 0;
  const failedLoginCount = stats?.by_action.find((x) => x.action === 'LOGIN_FAILED')?.count || 0;
  const deleteCount = stats?.by_action.find((x) => x.action === 'DELETE')?.count || 0;

  const hasFilters =
    !!filters.action ||
    !!filters.table_name ||
    !!filters.user_email ||
    !!filters.search ||
    !!filters.range;

  const columns = [
    {
      title: 'When',
      dataIndex: 'created_at',
      key: 'created_at',
      width: 170,
      render: (v: string) => (
        <Tooltip title={dayjs(v).format('YYYY-MM-DD HH:mm:ss')}>
          <div>
            <div style={{ fontWeight: 500, fontSize: 13 }}>
              {dayjs(v).format('DD MMM YYYY')}
            </div>
            <div style={{ fontSize: 12, color: '#8c8c8c' }}>
              {dayjs(v).format('HH:mm:ss')}
            </div>
          </div>
        </Tooltip>
      ),
    },
    {
      title: 'User',
      key: 'user',
      width: 240,
      render: (_: unknown, r: ActivityLog) => (
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <Avatar
            size={32}
            style={{ background: avatarColor(r.user_email), flexShrink: 0 }}
          >
            {userInitials(r.user_email)}
          </Avatar>
          <div style={{ minWidth: 0 }}>
            <div
              style={{
                fontWeight: 500,
                fontSize: 13,
                whiteSpace: 'nowrap',
                overflow: 'hidden',
                textOverflow: 'ellipsis',
              }}
            >
              {r.user_email || 'Anonymous'}
            </div>
            {r.user_role && (
              <div style={{ fontSize: 11, color: '#8c8c8c', textTransform: 'capitalize' }}>
                {r.user_role.replace('_', ' ')}
              </div>
            )}
          </div>
        </div>
      ),
    },
    {
      title: 'Action',
      dataIndex: 'action',
      key: 'action',
      width: 140,
      render: (v: string) => <ActionBadge action={v} />,
    },
    {
      title: 'Entity',
      key: 'entity',
      width: 200,
      render: (_: unknown, r: ActivityLog) => (
        <div>
          <div style={{ fontWeight: 500, fontSize: 13 }}>{r.entity_label}</div>
          {r.entity_name && (
            <div
              style={{
                fontSize: 12,
                color: '#8c8c8c',
                whiteSpace: 'nowrap',
                overflow: 'hidden',
                textOverflow: 'ellipsis',
                maxWidth: 180,
              }}
            >
              {r.entity_name}
            </div>
          )}
        </div>
      ),
    },
    {
      title: 'Description',
      dataIndex: 'description',
      key: 'description',
      ellipsis: true,
      render: (v: string | null) =>
        v ? (
          <span style={{ fontSize: 13 }}>{v}</span>
        ) : (
          <span style={{ color: '#bfbfbf' }}>—</span>
        ),
    },
    {
      title: 'IP',
      dataIndex: 'ip_address',
      key: 'ip_address',
      width: 130,
      render: (v: string | null) =>
        v ? (
          <span style={{ fontFamily: 'monospace', fontSize: 12, color: '#595959' }}>
            {v}
          </span>
        ) : (
          <span style={{ color: '#bfbfbf' }}>—</span>
        ),
    },
    {
      title: '',
      key: 'view',
      width: 56,
      align: 'center' as const,
      render: (_: unknown, r: ActivityLog) => (
        <Tooltip title="View details">
          <Button
            size="small"
            icon={<EyeOutlined />}
            onClick={() => setSelected(r)}
            type="text"
          />
        </Tooltip>
      ),
    },
  ];

  return (
    <div style={{ padding: '4px 0' }}>
      {/* Header */}
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          marginBottom: 24,
          flexWrap: 'wrap',
          gap: 12,
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
          <div
            style={{
              width: 44,
              height: 44,
              borderRadius: 10,
              background: '#722ed115',
              color: '#722ed1',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              fontSize: 22,
            }}
          >
            <HistoryOutlined />
          </div>
          <div>
            <Typography.Title level={4} style={{ margin: 0, lineHeight: 1.2 }}>
              Activity Logs
            </Typography.Title>
            <Typography.Text type="secondary" style={{ fontSize: 13 }}>
              Audit trail of every action across the portal
            </Typography.Text>
          </div>
        </div>
        <Space>
          <Tag color="purple" style={{ margin: 0 }}>
            Super Admin Only
          </Tag>
          <Button
            icon={<ReloadOutlined />}
            onClick={() => refetch()}
            loading={isFetching}
          >
            Refresh
          </Button>
        </Space>
      </div>

      {/* Stats */}
      <Row gutter={[16, 16]} style={{ marginBottom: 24 }}>
        <Col xs={12} sm={12} md={6}>
          <StatCard
            title="Total Events"
            value={totalEvents.toLocaleString()}
            icon={<HistoryOutlined />}
            color="#722ed1"
          />
        </Col>
        <Col xs={12} sm={12} md={6}>
          <StatCard
            title="Successful Logins"
            value={loginCount.toLocaleString()}
            icon={<LoginOutlined />}
            color="#13c2c2"
          />
        </Col>
        <Col xs={12} sm={12} md={6}>
          <StatCard
            title="Failed Logins"
            value={failedLoginCount.toLocaleString()}
            icon={<WarningOutlined />}
            color="#fa541c"
          />
        </Col>
        <Col xs={12} sm={12} md={6}>
          <StatCard
            title="Deletions"
            value={deleteCount.toLocaleString()}
            icon={<DeleteOutlined />}
            color="#f5222d"
          />
        </Col>
      </Row>

      {/* Filters */}
      <Card
        bordered={false}
        style={{ marginBottom: 16, boxShadow: '0 1px 2px rgba(0,0,0,0.04)' }}
        bodyStyle={{ padding: 16 }}
      >
        <Row gutter={[12, 12]} align="middle">
          <Col xs={24} md={8} lg={7}>
            <Input.Search
              placeholder="Search description, entity or email…"
              allowClear
              onSearch={(v) => {
                setFilters((f) => ({ ...f, search: v }));
                setPage(1);
              }}
              size="middle"
            />
          </Col>
          <Col xs={12} md={4} lg={3}>
            <Select
              placeholder="Action"
              allowClear
              value={filters.action}
              options={ACTION_OPTIONS}
              onChange={(v) => {
                setFilters((f) => ({ ...f, action: v }));
                setPage(1);
              }}
              style={{ width: '100%' }}
            />
          </Col>
          <Col xs={12} md={5} lg={4}>
            <Select
              placeholder="Entity type"
              allowClear
              showSearch
              optionFilterProp="label"
              value={filters.table_name}
              options={(entityTypes || []).map((e) => ({
                value: e.value,
                label: e.label,
              }))}
              onChange={(v) => {
                setFilters((f) => ({ ...f, table_name: v }));
                setPage(1);
              }}
              style={{ width: '100%' }}
            />
          </Col>
          <Col xs={24} md={7} lg={5}>
            <Input
              placeholder="User email"
              allowClear
              prefix={<UserOutlined style={{ color: '#bfbfbf' }} />}
              value={filters.user_email || ''}
              onChange={(e) => {
                setFilters((f) => ({ ...f, user_email: e.target.value }));
                setPage(1);
              }}
            />
          </Col>
          <Col xs={24} md={24} lg={5}>
            <RangePicker
              showTime
              value={filters.range as any}
              onChange={(v) => {
                setFilters((f) => ({ ...f, range: v as any }));
                setPage(1);
              }}
              style={{ width: '100%' }}
            />
          </Col>
          {hasFilters && (
            <Col xs={24}>
              <Button
                icon={<ClearOutlined />}
                onClick={clearFilters}
                size="small"
                type="link"
                style={{ paddingLeft: 0 }}
              >
                Clear all filters
              </Button>
            </Col>
          )}
        </Row>
      </Card>

      {/* Table / Mobile list */}
      <Card
        bordered={false}
        style={{ boxShadow: '0 1px 2px rgba(0,0,0,0.04)' }}
        bodyStyle={{ padding: 0 }}
      >
        {isMobile ? (
          <div style={{ padding: 12 }}>
            <List<ActivityLog>
              loading={isFetching}
              dataSource={data?.items || []}
              locale={{
                emptyText: (
                  <Empty
                    image={Empty.PRESENTED_IMAGE_SIMPLE}
                    description={hasFilters ? 'No events match your filters' : 'No activity yet'}
                  />
                ),
              }}
              renderItem={(r) => (
                <List.Item style={{ padding: 0, border: 'none', marginBottom: 8 }}>
                  <Card
                    size="small"
                    style={{ width: '100%' }}
                    bodyStyle={{ padding: 12 }}
                    hoverable
                    onClick={() => setSelected(r)}
                  >
                    <div style={{ display: 'flex', gap: 10, alignItems: 'flex-start' }}>
                      <Avatar
                        size={36}
                        style={{ background: avatarColor(r.user_email), flexShrink: 0 }}
                      >
                        {userInitials(r.user_email)}
                      </Avatar>
                      <div style={{ flex: 1, minWidth: 0 }}>
                        <div
                          style={{
                            display: 'flex',
                            justifyContent: 'space-between',
                            alignItems: 'flex-start',
                            gap: 8,
                          }}
                        >
                          <div style={{ minWidth: 0, flex: 1 }}>
                            <div
                              style={{
                                fontWeight: 600,
                                fontSize: 13,
                                whiteSpace: 'nowrap',
                                overflow: 'hidden',
                                textOverflow: 'ellipsis',
                              }}
                            >
                              {r.user_email || 'Anonymous'}
                            </div>
                            <div style={{ fontSize: 11, color: '#8c8c8c' }}>
                              {dayjs(r.created_at).format('DD MMM YYYY, HH:mm:ss')}
                            </div>
                          </div>
                          <ActionBadge action={r.action} />
                        </div>
                        <div style={{ fontSize: 13, marginTop: 6 }}>
                          <span style={{ color: '#8c8c8c' }}>{r.entity_label}</span>
                          {r.entity_name && (
                            <span style={{ marginLeft: 6, color: '#262626' }}>
                              · {r.entity_name}
                            </span>
                          )}
                        </div>
                        {r.description && (
                          <div
                            style={{
                              fontSize: 12,
                              color: '#595959',
                              marginTop: 4,
                              overflow: 'hidden',
                              textOverflow: 'ellipsis',
                              display: '-webkit-box',
                              WebkitLineClamp: 2,
                              WebkitBoxOrient: 'vertical',
                            }}
                          >
                            {r.description}
                          </div>
                        )}
                      </div>
                    </div>
                  </Card>
                </List.Item>
              )}
            />
            <div style={{ display: 'flex', justifyContent: 'center', padding: '8px 0 4px' }}>
              <Pagination
                size="small"
                simple
                current={page}
                total={data?.total || 0}
                pageSize={pageSize}
                onChange={(p) => setPage(p)}
              />
            </div>
          </div>
        ) : (
          <Table<ActivityLog>
            rowKey="id"
            loading={isFetching}
            columns={columns as any}
            dataSource={data?.items || []}
            locale={{
              emptyText: (
                <div style={{ padding: '40px 0' }}>
                  <Empty
                    image={Empty.PRESENTED_IMAGE_SIMPLE}
                    description={hasFilters ? 'No events match your filters' : 'No activity yet'}
                  />
                </div>
              ),
            }}
            pagination={{
              current: page,
              pageSize,
              total: data?.total || 0,
              showSizeChanger: true,
              pageSizeOptions: ['25', '50', '100', '200'],
              onChange: (p, ps) => {
                setPage(p);
                setPageSize(ps);
              },
              showTotal: (total) => `${total.toLocaleString()} total events`,
              style: { padding: '12px 16px', margin: 0 },
            }}
            scroll={{ x: 1100 }}
            rowClassName={() => 'bv-activity-row'}
          />
        )}
      </Card>

      <style>{`
        .bv-activity-row > td { padding-top: 14px !important; padding-bottom: 14px !important; }
      `}</style>

      {/* Detail drawer */}
      <Drawer
        title={
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <EyeOutlined />
            <span>Event Details</span>
          </div>
        }
        open={!!selected}
        onClose={() => setSelected(null)}
        width={isMobile ? '100%' : 560}
      >
        {selected && (
          <>
            <div
              style={{
                background: '#fafafa',
                padding: 16,
                borderRadius: 8,
                marginBottom: 20,
                display: 'flex',
                alignItems: 'center',
                gap: 12,
              }}
            >
              <Avatar
                size={44}
                style={{ background: avatarColor(selected.user_email) }}
              >
                {userInitials(selected.user_email)}
              </Avatar>
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ fontWeight: 600, fontSize: 14 }}>
                  {selected.user_email || 'Anonymous'}
                </div>
                {selected.user_role && (
                  <div style={{ fontSize: 12, color: '#8c8c8c', textTransform: 'capitalize' }}>
                    {selected.user_role.replace('_', ' ')}
                  </div>
                )}
              </div>
              <ActionBadge action={selected.action} />
            </div>

            <Descriptions
              column={1}
              size="small"
              labelStyle={{ width: 110, color: '#8c8c8c', fontWeight: 500 }}
              contentStyle={{ color: '#262626' }}
            >
              <Descriptions.Item label="When">
                {dayjs(selected.created_at).format('DD MMM YYYY, HH:mm:ss')}
                <span style={{ marginLeft: 6, color: '#bfbfbf', fontSize: 12 }}>
                  ({dayjs(selected.created_at).fromNow?.() || ''})
                </span>
              </Descriptions.Item>
              <Descriptions.Item label="Entity">
                <Tag>{selected.entity_label}</Tag>
                {selected.entity_name && <span> {selected.entity_name}</span>}
              </Descriptions.Item>
              <Descriptions.Item label="Record ID">
                <span style={{ fontFamily: 'monospace' }}>{selected.record_id}</span>
              </Descriptions.Item>
              <Descriptions.Item label="Description">
                {selected.description || <span style={{ color: '#bfbfbf' }}>—</span>}
              </Descriptions.Item>
              <Descriptions.Item label="IP Address">
                <Space size={6}>
                  <GlobalOutlined style={{ color: '#bfbfbf' }} />
                  <span style={{ fontFamily: 'monospace' }}>
                    {selected.ip_address || '—'}
                  </span>
                </Space>
              </Descriptions.Item>
              <Descriptions.Item label="Device">
                <Space size={6} align="start">
                  <DesktopOutlined style={{ color: '#bfbfbf', marginTop: 4 }} />
                  <span style={{ fontSize: 12, wordBreak: 'break-all', color: '#595959' }}>
                    {selected.user_agent || '—'}
                  </span>
                </Space>
              </Descriptions.Item>
            </Descriptions>

            {(selected.old_values || selected.new_values) && (
              <div style={{ marginTop: 24 }}>
                <Typography.Title level={5} style={{ marginBottom: 12 }}>
                  Changes
                </Typography.Title>
                {selected.old_values && (
                  <div style={{ marginBottom: 12 }}>
                    <Typography.Text strong style={{ fontSize: 12, color: '#8c8c8c' }}>
                      BEFORE
                    </Typography.Text>
                    <pre
                      style={{
                        background: '#fff1f0',
                        border: '1px solid #ffccc7',
                        padding: 12,
                        borderRadius: 6,
                        fontSize: 12,
                        maxHeight: 220,
                        overflow: 'auto',
                        margin: '6px 0 0',
                      }}
                    >
                      {JSON.stringify(selected.old_values, null, 2)}
                    </pre>
                  </div>
                )}
                {selected.new_values && (
                  <div>
                    <Typography.Text strong style={{ fontSize: 12, color: '#8c8c8c' }}>
                      AFTER
                    </Typography.Text>
                    <pre
                      style={{
                        background: '#f6ffed',
                        border: '1px solid #b7eb8f',
                        padding: 12,
                        borderRadius: 6,
                        fontSize: 12,
                        maxHeight: 220,
                        overflow: 'auto',
                        margin: '6px 0 0',
                      }}
                    >
                      {JSON.stringify(selected.new_values, null, 2)}
                    </pre>
                  </div>
                )}
              </div>
            )}
          </>
        )}
      </Drawer>
    </div>
  );
}
