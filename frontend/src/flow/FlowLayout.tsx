import { Layout, Menu, Select, Typography, Button, Tag, Grid, Space, Badge } from 'antd';
import {
  ShoppingOutlined,
  ExperimentOutlined,
  ShopOutlined,
  HomeOutlined,
  LoginOutlined,
} from '@ant-design/icons';
import { useEffect } from 'react';
import { Outlet, useNavigate, useLocation } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { useFlowRole, ROLE_LABELS } from './FlowContext';
import { flowSummaryApi } from './api.endpoints';
import type { FlowRole } from './types';

const { Header, Content } = Layout;

const NAV: { key: string; label: string; icon: React.ReactNode; role: FlowRole }[] = [
  { key: '/flow/sales', label: 'Sales', icon: <ShoppingOutlined />, role: 'sales' },
  { key: '/flow/planning', label: 'Production Planning', icon: <ExperimentOutlined />, role: 'production_planning' },
  { key: '/flow/purchasing', label: 'Purchasing', icon: <ShopOutlined />, role: 'purchasing' },
];

export default function FlowLayout() {
  const navigate = useNavigate();
  const location = useLocation();
  const { role, setRole } = useFlowRole();
  const screens = Grid.useBreakpoint();
  const isMobile = !screens.md;

  const { data: summary } = useQuery({
    queryKey: ['flow-summary'],
    queryFn: flowSummaryApi.get,
    refetchInterval: 20000,
  });

  // Opening a department's page directly (deep link, or a link from another
  // screen) switches the acting role to match, so the header never disagrees
  // with what is on screen.
  useEffect(() => {
    const match = NAV.find((n) => location.pathname.startsWith(n.key));
    if (match && match.role !== role) setRole(match.role);
  }, [location.pathname, role, setRole]);

  const badgeFor = (r: FlowRole): number => {
    if (!summary) return 0;
    if (r === 'sales') return summary.sales.submitted;
    if (r === 'production_planning') return summary.production_planning.awaiting_review;
    return summary.purchasing.open;
  };

  // The switcher decides what you can open — that's the whole point of it.
  const items = NAV.filter((n) => n.role === role).map((n) => ({
    key: n.key,
    icon: n.icon,
    label: (
      <Space size={6}>
        {n.label}
        {badgeFor(n.role) > 0 && <Badge count={badgeFor(n.role)} size="small" />}
      </Space>
    ),
  }));
  const allItems = [
    { key: '/flow', icon: <HomeOutlined />, label: 'Overview' },
    ...items,
  ];

  const selected =
    allItems
      .map((i) => i.key)
      .filter((k) => k !== '/flow' && location.pathname.startsWith(k))[0] || '/flow';

  const handleRoleChange = (r: FlowRole) => {
    setRole(r);
    // Land on the new department's own screen so the handoff is obvious.
    navigate(NAV.find((n) => n.role === r)!.key);
  };

  return (
    <Layout style={{ minHeight: '100vh' }}>
      <Header
        style={{
          display: 'flex',
          alignItems: 'center',
          gap: 16,
          padding: isMobile ? '0 12px' : '0 24px',
          borderBottom: '1px solid #E8DDD0',
          position: 'sticky',
          top: 0,
          zIndex: 10,
          height: 64,
        }}
      >
        <div
          style={{ display: 'flex', alignItems: 'center', gap: 10, cursor: 'pointer' }}
          onClick={() => navigate('/flow')}
        >
          <img src="/logo.png" alt="" style={{ height: 34, width: 34, objectFit: 'contain' }} />
          {!isMobile && (
            <Typography.Text strong style={{ fontSize: 16 }}>
              Mrunal Printers
            </Typography.Text>
          )}
          <Tag color="purple" style={{ marginInlineStart: 4 }}>New Flow</Tag>
        </div>

        <Menu
          mode="horizontal"
          selectedKeys={[selected]}
          items={allItems}
          onClick={({ key }) => navigate(key)}
          style={{ flex: 1, minWidth: 0, border: 'none', background: 'transparent' }}
        />

        <Space size={8}>
          {!isMobile && (
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
              Acting as
            </Typography.Text>
          )}
          <Select
            value={role}
            onChange={handleRoleChange}
            style={{ width: isMobile ? 150 : 190 }}
            options={(Object.keys(ROLE_LABELS) as FlowRole[]).map((r) => ({
              value: r,
              label: ROLE_LABELS[r],
            }))}
          />
          <Button icon={<LoginOutlined />} onClick={() => navigate('/login')}>
            {isMobile ? '' : 'Exit'}
          </Button>
        </Space>
      </Header>

      <Content style={{ margin: isMobile ? 12 : 24 }}>
        <div style={{ maxWidth: 1400, margin: '0 auto' }}>
          <Outlet />
        </div>
      </Content>
    </Layout>
  );
}
