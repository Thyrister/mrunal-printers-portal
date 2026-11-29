import { Row, Col, Card, Statistic, Typography, Table, Tag, Spin, Empty, Badge, Result, Button } from 'antd';
import {
  WalletOutlined,
  ShoppingCartOutlined,
  RiseOutlined,
  PrinterOutlined,
  WarningOutlined,
  TeamOutlined,
  ExperimentOutlined,
  HeatMapOutlined,
  ClockCircleOutlined,
  CalendarOutlined,
} from '@ant-design/icons';
import { useQuery } from '@tanstack/react-query';
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer, PieChart, Pie, Cell } from 'recharts';
import { dashboardApi, type DeliveryTrackerItem } from '../api/dashboard';
import { useAuth } from '../context/AuthContext';
import dayjs from 'dayjs';

const COLORS = ['#1677ff', '#52c41a', '#faad14', '#ff4d4f', '#722ed1', '#13c2c2'];

export default function Dashboard() {
  const { can } = useAuth();
  // Money figures are only for people with the Financials permission.
  const showMoney = can('financials.view');
  // Stock Value is a money figure, so the second row has 3 or 2 cards.
  const secondRowSpan = showMoney ? 8 : 12;
  const { data: summary, isLoading: summaryLoading, error: summaryError, refetch: refetchSummary } = useQuery({
    queryKey: ['dashboard-summary'],
    queryFn: dashboardApi.summary,
  });

  const { data: salesByMonth } = useQuery({
    queryKey: ['sales-by-month'],
    queryFn: () => dashboardApi.salesByMonth(),
    enabled: showMoney,
  });

  const { data: jobsSummary } = useQuery({
    queryKey: ['jobs-summary'],
    queryFn: dashboardApi.jobsSummary,
  });

  const { data: overdueJobs } = useQuery({
    queryKey: ['overdue-jobs'],
    queryFn: dashboardApi.overdueJobs,
  });

  const { data: materialStatus } = useQuery({
    queryKey: ['material-status'],
    queryFn: dashboardApi.materialStatus,
  });

  const { data: heatmapData } = useQuery({
    queryKey: ['orders-heatmap'],
    queryFn: () => dashboardApi.ordersHeatmap(90),
  });

  const { data: deliveryTracker } = useQuery({
    queryKey: ['delivery-tracker'],
    queryFn: dashboardApi.deliveryTracker,
  });

  if (summaryLoading) return <Spin size="large" style={{ display: 'block', margin: '100px auto' }} />;

  if (summaryError || !summary) {
    const msg = (summaryError as any)?.message || 'Could not load dashboard data.';
    return (
      <Result
        status="warning"
        title="Unable to load dashboard"
        subTitle={msg}
        extra={<Button type="primary" onClick={() => refetchSummary()}>Retry</Button>}
      />
    );
  }

  const s = summary;
  const profitColor = (s.month_profit ?? 0) >= 0 ? '#52c41a' : '#ff4d4f';

  const jobsPieData = jobsSummary
    ? Object.entries(jobsSummary).map(([name, value]) => ({ name: name.replace('_', ' '), value })).filter((d) => d.value > 0)
    : [];

  const lowStockMaterials = materialStatus?.filter((m) => m.is_low_stock) || [];

  return (
    <div>
      <Typography.Title level={4} style={{ marginBottom: 24 }}>Dashboard</Typography.Title>

      {/* KPI Cards */}
      <Row gutter={[16, 16]} style={{ marginBottom: 24 }}>
        {showMoney && (
        <Col xs={24} sm={12} lg={6}>
          <Card className="stat-card" hoverable>
            <Statistic
              title="Monthly Sales"
              value={s.month_sales}
              prefix={<WalletOutlined style={{ color: '#1677ff' }} />}
              precision={0}
              valueStyle={{ color: '#1677ff' }}
              formatter={(v) => `₹${Number(v).toLocaleString('en-IN')}`}
            />
          </Card>
        </Col>
        )}
        {showMoney && (
        <Col xs={24} sm={12} lg={6}>
          <Card className="stat-card" hoverable>
            <Statistic
              title="Monthly Purchases"
              value={s.month_purchases}
              prefix={<ShoppingCartOutlined style={{ color: '#722ed1' }} />}
              precision={0}
              valueStyle={{ color: '#722ed1' }}
              formatter={(v) => `₹${Number(v).toLocaleString('en-IN')}`}
            />
          </Card>
        </Col>
        )}
        {showMoney && (
        <Col xs={24} sm={12} lg={6}>
          <Card className="stat-card" hoverable>
            <Statistic
              title="Monthly Profit"
              value={s.month_profit}
              prefix={<RiseOutlined style={{ color: profitColor }} />}
              precision={0}
              valueStyle={{ color: profitColor }}
              formatter={(v) => `₹${Number(v).toLocaleString('en-IN')}`}
              suffix={<span style={{ fontSize: 14, color: profitColor }}>({s.month_profit_pct}%)</span>}
            />
          </Card>
        </Col>
        )}
        <Col xs={24} sm={12} lg={6}>
          <Card className="stat-card" hoverable>
            <Statistic
              title="Active Job Cards"
              value={s.active_jobs}
              prefix={<PrinterOutlined style={{ color: '#faad14' }} />}
              valueStyle={{ color: '#141414' }}
              suffix={s.overdue_jobs > 0 ? <Tag color="error">{s.overdue_jobs} overdue</Tag> : undefined}
            />
          </Card>
        </Col>
      </Row>

      {/* Second row */}
      <Row gutter={[16, 16]} style={{ marginBottom: 24 }}>
        <Col xs={24} sm={secondRowSpan}>
          <Card className="stat-card" hoverable>
            <Statistic title="Total Customers" value={s.total_customers} prefix={<TeamOutlined style={{ color: '#52c41a' }} />} />
          </Card>
        </Col>
        {showMoney && (
        <Col xs={24} sm={secondRowSpan}>
          <Card className="stat-card" hoverable>
            <Statistic
              title="Stock Value"
              value={s.total_stock_value}
              prefix={<ExperimentOutlined style={{ color: '#f5222d' }} />}
              formatter={(v) => `₹${Number(v).toLocaleString('en-IN')}`}
            />
          </Card>
        </Col>
        )}
        <Col xs={24} sm={secondRowSpan}>
          <Card className="stat-card" hoverable>
            <Statistic
              title="Overdue Orders"
              value={s.overdue_orders || 0}
              prefix={<ClockCircleOutlined style={{ color: s.overdue_orders > 0 ? '#ff4d4f' : '#52c41a' }} />}
              valueStyle={{ color: s.overdue_orders > 0 ? '#ff4d4f' : '#141414' }}
            />
          </Card>
        </Col>
      </Row>

      {/* Charts */}
      <Row gutter={[16, 16]} style={{ marginBottom: 24 }}>
        {showMoney && (
        <Col xs={24} lg={16}>
          <Card title="Sales vs Purchases (Monthly)" bodyStyle={{ padding: '12px 0' }}>
            {salesByMonth && salesByMonth.length > 0 ? (
              <ResponsiveContainer width="100%" height={320}>
                <BarChart data={salesByMonth} margin={{ top: 5, right: 30, left: 20, bottom: 5 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                  <XAxis dataKey="month" />
                  <YAxis tickFormatter={(v) => `₹${(v / 1000).toFixed(0)}k`} />
                  <Tooltip formatter={(v: number) => `₹${v.toLocaleString('en-IN')}`} />
                  <Legend />
                  <Bar dataKey="sales" fill="#1677ff" name="Sales" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="purchases" fill="#722ed1" name="Purchases" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <Empty description="No data yet" style={{ padding: 40 }} />
            )}
          </Card>
        </Col>
        )}
        <Col xs={24} lg={showMoney ? 8 : 24}>
          <Card title="Job Cards by Status">
            {jobsPieData.length > 0 ? (
              <ResponsiveContainer width="100%" height={320}>
                <PieChart>
                  <Pie
                    data={jobsPieData}
                    cx="50%"
                    cy="50%"
                    innerRadius={60}
                    outerRadius={100}
                    dataKey="value"
                    label={({ name, value }) => `${name}: ${value}`}
                    paddingAngle={2}
                  >
                    {jobsPieData.map((_, i) => (
                      <Cell key={i} fill={COLORS[i % COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
            ) : (
              <Empty description="No jobs yet" style={{ padding: 40 }} />
            )}
          </Card>
        </Col>
      </Row>

      {/* Order Status Heatmap */}
      <Row gutter={[16, 16]} style={{ marginBottom: 24 }}>
        <Col span={24}>
          <Card
            title={
              <span>
                <HeatMapOutlined style={{ color: '#1677ff', marginRight: 8 }} />
                Order Status Heatmap (Last 90 Days)
              </span>
            }
          >
            {heatmapData && heatmapData.length > 0 ? (
              <ResponsiveContainer width="100%" height={300}>
                <BarChart data={heatmapData.map((d) => ({ ...d, date: dayjs(d.date).format('DD MMM') }))} margin={{ top: 5, right: 30, left: 20, bottom: 5 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                  <XAxis dataKey="date" tick={{ fontSize: 11 }} interval="preserveStartEnd" />
                  <YAxis allowDecimals={false} />
                  <Tooltip />
                  <Legend />
                  <Bar dataKey="draft" stackId="status" fill="#8c8c8c" name="Draft" radius={[0, 0, 0, 0]} />
                  <Bar dataKey="confirmed" stackId="status" fill="#1677ff" name="Confirmed" />
                  <Bar dataKey="completed" stackId="status" fill="#52c41a" name="Completed" />
                  <Bar dataKey="cancelled" stackId="status" fill="#ff4d4f" name="Cancelled" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <Empty description="No order data for heatmap" style={{ padding: 40 }} />
            )}
          </Card>
        </Col>
      </Row>

      {/* Delivery Tracker */}
      <Row gutter={[16, 16]} style={{ marginBottom: 24 }}>
        <Col span={24}>
          <Card
            title={
              <span>
                <CalendarOutlined style={{ color: '#1677ff', marginRight: 8 }} />
                Order Delivery Tracker
                {deliveryTracker && (
                  <span style={{ marginLeft: 16, fontSize: 13, fontWeight: 400 }}>
                    <Badge count={deliveryTracker.summary.overdue_count} style={{ backgroundColor: '#ff4d4f', marginRight: 8 }} />
                    <span style={{ color: '#8c8c8c' }}>overdue</span>
                    <Badge count={deliveryTracker.summary.due_today_count} style={{ backgroundColor: '#faad14', marginLeft: 12, marginRight: 8 }} />
                    <span style={{ color: '#8c8c8c' }}>due today</span>
                    <Badge count={deliveryTracker.summary.due_this_week_count} style={{ backgroundColor: '#1677ff', marginLeft: 12, marginRight: 8 }} />
                    <span style={{ color: '#8c8c8c' }}>this week</span>
                  </span>
                )}
              </span>
            }
          >
            {deliveryTracker && (deliveryTracker.overdue.length > 0 || deliveryTracker.due_today.length > 0 || deliveryTracker.due_this_week.length > 0 || deliveryTracker.upcoming.length > 0) ? (
              <Table
                dataSource={[
                  ...deliveryTracker.overdue.map((o: DeliveryTrackerItem) => ({ ...o, _category: 'overdue' })),
                  ...deliveryTracker.due_today.map((o: DeliveryTrackerItem) => ({ ...o, _category: 'due_today' })),
                  ...deliveryTracker.due_this_week.map((o: DeliveryTrackerItem) => ({ ...o, _category: 'due_this_week' })),
                  ...deliveryTracker.upcoming.map((o: DeliveryTrackerItem) => ({ ...o, _category: 'upcoming' })),
                ]}
                rowKey="id"
                pagination={false}
                size="small"
                scroll={{ x: 700 }}
                columns={[
                  { title: 'Order #', dataIndex: 'order_number', width: 80 },
                  { title: 'Customer', dataIndex: 'customer_name' },
                  { title: 'PO No.', dataIndex: 'po_number', width: 100, render: (v: string | null) => v || '—' },
                  {
                    title: 'Deliver By',
                    dataIndex: 'deliver_by_date',
                    width: 110,
                    render: (d: string | null) => d ? dayjs(d).format('DD MMM YYYY') : '—',
                  },
                  {
                    title: 'Status',
                    key: 'delivery_status',
                    width: 120,
                    render: (_: unknown, r: DeliveryTrackerItem & { _category: string }) => {
                      const labels: Record<string, { color: string; text: string }> = {
                        overdue: { color: 'error', text: `OVERDUE (${Math.abs(r.days_remaining)}d)` },
                        due_today: { color: 'warning', text: 'DUE TODAY' },
                        due_this_week: { color: 'processing', text: `${r.days_remaining}d left` },
                        upcoming: { color: 'default', text: `${r.days_remaining}d left` },
                      };
                      const l = labels[r._category] || labels.upcoming;
                      return <Tag color={l.color}>{l.text}</Tag>;
                    },
                  },
                  ...(showMoney ? [{
                    title: 'Total',
                    dataIndex: 'total',
                    width: 100,
                    align: 'right' as const,
                    render: (v: number | null) => (v == null ? '—' : `₹${v.toLocaleString('en-IN')}`),
                  }] : []),
                ]}
              />
            ) : (
              <Empty description="No active orders with delivery dates" />
            )}
          </Card>
        </Col>
      </Row>

      {/* Tables */}
      <Row gutter={[16, 16]}>
        <Col xs={24} lg={12}>
          <Card
            title={
              <span>
                <WarningOutlined style={{ color: '#faad14', marginRight: 8 }} />
                Overdue Jobs
              </span>
            }
          >
            {overdueJobs && overdueJobs.length > 0 ? (
              <Table
                dataSource={overdueJobs}
                rowKey="id"
                pagination={false}
                size="small"
                scroll={{ x: 500 }}
                columns={[
                  { title: 'Job #', dataIndex: 'job_number', width: 70 },
                  { title: 'Party', dataIndex: 'party_name' },
                  { title: 'Job', dataIndex: 'job_name' },
                  {
                    title: 'Due',
                    dataIndex: 'delivery_date',
                    render: (d: string) => d ? dayjs(d).format('DD MMM') : '—',
                  },
                  {
                    title: 'Status',
                    dataIndex: 'status',
                    render: (s: string) => <Tag color="warning">{s.replace('_', ' ')}</Tag>,
                  },
                ]}
              />
            ) : (
              <Empty description="No overdue jobs" />
            )}
          </Card>
        </Col>
        <Col xs={24} lg={12}>
          <Card
            title={
              <span>
                <ExperimentOutlined style={{ color: '#f5222d', marginRight: 8 }} />
                Low Stock Inventory
              </span>
            }
          >
            {lowStockMaterials.length > 0 ? (
              <Table
                dataSource={lowStockMaterials}
                rowKey="id"
                pagination={false}
                size="small"
                scroll={{ x: 400 }}
                columns={[
                  { title: 'Material', dataIndex: 'name' },
                  { title: 'Unit', dataIndex: 'unit' },
                  {
                    title: 'Stock',
                    dataIndex: 'current_stock',
                    render: (v: number) => <span style={{ color: '#f5222d', fontWeight: 600 }}>{v.toFixed(2)}</span>,
                  },
                  { title: 'Threshold', dataIndex: 'low_stock_threshold', render: (v: number) => v.toFixed(2) },
                ]}
              />
            ) : (
              <Empty description="All materials adequately stocked" />
            )}
          </Card>
        </Col>
      </Row>
    </div>
  );
}
