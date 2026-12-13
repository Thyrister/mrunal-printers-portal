import React, { useState, useEffect } from 'react';
import { Layout, Menu, Avatar, Dropdown, Typography, Button, Badge, Popover, List, Tag, Empty, Drawer, Grid } from 'antd';
import {
  DashboardOutlined,
  TeamOutlined,
  ShopOutlined,
  ShoppingCartOutlined,
  PrinterOutlined,
  ExperimentOutlined,
  SettingOutlined,
  LogoutOutlined,
  UserOutlined,
  MenuFoldOutlined,
  MenuUnfoldOutlined,
  BellOutlined,
  CheckOutlined,
  SunOutlined,
  MoonOutlined,
  CloseOutlined,
  FileTextOutlined,
  QuestionCircleOutlined,
  CarOutlined,
  HistoryOutlined,
  BarChartOutlined,
  CalculatorOutlined,
  ScheduleOutlined,
} from '@ant-design/icons';
import type { MenuProps } from 'antd';
import { useNavigate, useLocation, Outlet } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useAuth } from '../context/AuthContext';
import { useTheme } from '../context/ThemeContext';
import { notificationsApi } from '../api/notifications';
import { dayEndApi } from '../api/dayEnd';
import type { Notification, PermissionKey } from '../types';
import dayjs from 'dayjs';
import relativeTime from 'dayjs/plugin/relativeTime';

dayjs.extend(relativeTime);

const { Sider, Header, Content } = Layout;
const { useBreakpoint } = Grid;

// Menu is grouped by department; Sales and Purchasing open as drop-downs.
// Orders appear twice, pre-filtered, because sales and purchase orders belong
// to different departments even though they share one screen.
type NavLeaf = { key: string; icon: React.ReactNode; label: string; permission?: PermissionKey };
type NavSubmenu = { key: string; icon: React.ReactNode; label: string; children: NavLeaf[] };

const dashboardItem: NavLeaf = { key: '/', icon: <DashboardOutlined />, label: 'Dashboard', permission: 'dashboard.view' };
const inventoryItem: NavLeaf = { key: '/inventory', icon: <ExperimentOutlined />, label: 'Inventory', permission: 'inventory.view' };
const settingsItem: NavLeaf = { key: '/settings', icon: <SettingOutlined />, label: 'Settings' };

const navSubmenus: NavSubmenu[] = [
  {
    key: 'sales',
    icon: <ShoppingCartOutlined />,
    label: 'Sales',
    children: [
      { key: '/customers', icon: <TeamOutlined />, label: 'Customers', permission: 'customers.view' },
      { key: '/orders?type=sale', icon: <ShoppingCartOutlined />, label: 'Sales Orders', permission: 'orders.view' },
      { key: '/orders?type=enquiry', icon: <QuestionCircleOutlined />, label: 'Enquiries', permission: 'orders.view' },
      { key: '/billing', icon: <FileTextOutlined />, label: 'Billing', permission: 'billing.view' },
      { key: '/cost-calculator', icon: <CalculatorOutlined />, label: 'Cost Calculator', permission: 'costing.use' },
    ],
  },
  {
    key: 'purchasing',
    icon: <ShopOutlined />,
    label: 'Purchasing',
    children: [
      { key: '/suppliers', icon: <ShopOutlined />, label: 'Suppliers', permission: 'suppliers.view' },
      { key: '/orders?type=purchase', icon: <ShoppingCartOutlined />, label: 'Purchase Orders', permission: 'orders.view' },
    ],
  },
];

const toolItems: NavLeaf[] = [
  { key: '/reports', icon: <BarChartOutlined />, label: 'Work Reports', permission: 'reports.view' },
  { key: '/activity-logs', icon: <HistoryOutlined />, label: 'Activity Logs', permission: 'logs.view' },
];

// Everyone's own inbox. Day-End Inputs appears only for someone who has worked
// on a stage that takes material and has not handed that day in yet.
const notificationsItem: NavLeaf = { key: '/notifications', icon: <BellOutlined />, label: 'Notifications' };
const dayEndItem: NavLeaf = { key: '/day-end', icon: <ScheduleOutlined />, label: 'Day-End Inputs' };
const personalItems: NavLeaf[] = [notificationsItem, dayEndItem];

const leaf = ({ key, icon, label }: NavLeaf) => ({ key, icon, label });

/** Ant Menu items for the sidebar: only what the user's permissions allow. */
function buildMenu(can: (p: PermissionKey) => boolean, unread: number, dayEndPending: number): MenuProps['items'] {
  const allowed = (item: NavLeaf) => !item.permission || can(item.permission);
  // Completed job cards wait here until they are delivered.
  const deliveryItem: NavLeaf = { key: '/delivery', icon: <CarOutlined />, label: 'Delivery', permission: 'jobs.view_all' };
  const jobCard = { key: '/jobs', icon: <PrinterOutlined />, label: can('jobs.view_all') ? 'Job Card' : 'My Job Cards' };
  const items: NonNullable<MenuProps['items']> = [];
  if (allowed(dashboardItem)) items.push(leaf(dashboardItem));
  items.push({
    type: 'group',
    label: 'My Work',
    children: [
      [notificationsItem, unread] as const,
      ...(dayEndPending > 0 ? [[dayEndItem, dayEndPending] as const] : []),
    ].map(([item, count]) =>
      count > 0
        ? {
            ...leaf(item),
            label: (
              <span style={{ display: 'inline-flex', alignItems: 'center', gap: 8 }}>
                {item.label}
                <Badge count={count} size="small" />
              </span>
            ),
          }
        : leaf(item),
    ),
  });
  for (const m of navSubmenus) {
    // Job cards sit with Sales for everyone who can open them.
    const children: NavLeaf[] = m.key === 'sales'
      ? [...m.children.slice(0, 3), jobCard, deliveryItem, ...m.children.slice(3)]
      : m.children;
    const visible = children.filter(allowed).map(leaf);
    if (visible.length === 0) continue;
    if (m.key === 'sales' && visible.length === 1 && visible[0]?.key === '/jobs') {
      // Someone who only works on job cards gets them as a plain entry.
      items.push({ type: 'group', label: 'Production Planning', children: visible });
      continue;
    }
    items.push({ key: m.key, icon: m.icon, label: m.label, children: visible });
  }
  if (allowed(inventoryItem)) items.push(leaf(inventoryItem));
  items.push({ type: 'divider' });
  const tools = toolItems.filter(allowed);
  if (tools.length) items.push({ type: 'group', label: 'Tools', children: tools.map(leaf) });
  items.push(leaf(settingsItem));
  return items;
}

/** Every selectable route key, flattened — used to resolve the highlight. */
const allNavKeys: string[] = [
  dashboardItem.key,
  ...personalItems.map((p) => p.key),
  '/jobs',
  '/delivery',
  ...navSubmenus.flatMap((m) => m.children.map((c) => c.key)),
  inventoryItem.key,
  ...toolItems.map((a) => a.key),
  settingsItem.key,
];

/** The drop-down (Sales / Purchasing) that holds a route key, if any. */
const submenuOf = (key: string) => navSubmenus.find((m) => m.children.some((c) => c.key === key))?.key;

export default function AppLayout() {
  const [collapsed, setCollapsed] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const screens = useBreakpoint();
  const isMobile = !screens.md; // < 768px
  const navigate = useNavigate();
  const location = useLocation();
  const { user, logout, can } = useAuth();
  const { isDark, toggle: toggleTheme } = useTheme();
  const queryClient = useQueryClient();

  // Close drawer on route change
  useEffect(() => { setDrawerOpen(false); }, [location.pathname]);

  const { data: unreadCount = 0 } = useQuery({
    queryKey: ['notifications-unread'],
    queryFn: notificationsApi.unreadCount,
    refetchInterval: 30000,
  });

  const { data: dayEndPending } = useQuery({
    queryKey: ['day-end-pending'],
    queryFn: dayEndApi.pending,
    refetchInterval: 60000,
  });
  const menuItems = buildMenu(can, unreadCount, dayEndPending?.count ?? 0);

  const { data: notifications = [] } = useQuery({
    queryKey: ['notifications'],
    queryFn: notificationsApi.list,
    enabled: notifOpen,
  });

  const handleMarkRead = async (id: number) => {
    await notificationsApi.markRead(id);
    queryClient.invalidateQueries({ queryKey: ['notifications'] });
    queryClient.invalidateQueries({ queryKey: ['notifications-unread'] });
  };

  const handleMarkAllRead = async () => {
    await notificationsApi.markAllRead();
    queryClient.invalidateQueries({ queryKey: ['notifications'] });
    queryClient.invalidateQueries({ queryKey: ['notifications-unread'] });
  };

  const typeColor: Record<string, string> = { info: 'blue', success: 'green', warning: 'orange', error: 'red' };

  const notificationContent = (
    <div style={{ width: 360, maxHeight: 420, overflow: 'auto' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '0 0 8px' }}>
        <Button type="link" size="small" style={{ padding: 0 }} onClick={() => { navigate('/notifications'); setNotifOpen(false); }}>
          <Typography.Text strong>Notifications</Typography.Text>
        </Button>
        {unreadCount > 0 && (
          <Button type="link" size="small" icon={<CheckOutlined />} onClick={handleMarkAllRead}>
            Mark all read
          </Button>
        )}
      </div>
      {notifications.length === 0 ? (
        <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="No notifications" />
      ) : (
        <List
          dataSource={notifications}
          renderItem={(item: Notification) => (
            <List.Item
              style={{
                background: item.is_read ? 'transparent' : '#f0f5ff',
                padding: '8px 12px',
                borderRadius: 6,
                marginBottom: 4,
                cursor: item.is_read ? 'default' : 'pointer',
              }}
              onClick={() => {
                if (!item.is_read) handleMarkRead(item.id);
                if (item.link) { navigate(item.link); setNotifOpen(false); }
              }}
            >
              <List.Item.Meta
                title={
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                    <Tag color={typeColor[item.type] || 'default'} style={{ margin: 0 }}>{item.type}</Tag>
                    <span style={{ fontWeight: item.is_read ? 400 : 600, fontSize: 13 }}>{item.title}</span>
                  </div>
                }
                description={
                  <div>
                    <div style={{ fontSize: 12, color: '#666' }}>{item.message}</div>
                    <div style={{ fontSize: 11, color: '#999', marginTop: 2 }}>{dayjs(item.created_at).fromNow()}</div>
                  </div>
                }
              />
            </List.Item>
          )}
        />
      )}
    </div>
  );

  // Match on path first, then disambiguate the two Orders entries by their
  // ?type= filter so the right one highlights.
  const selectedKey = (() => {
    const search = new URLSearchParams(location.search);
    const type = search.get('type');
    const candidates = allNavKeys.filter((k) => {
      const path = k.split('?')[0];
      return path !== '/' && location.pathname.startsWith(path);
    });
    if (candidates.length === 0) return '/';
    const exact = candidates.find((k) => k.includes(`type=${type}`));
    // No match means an unfiltered view (e.g. all orders): highlight nothing
    // rather than wrongly claiming Sales Orders.
    return exact || candidates.find((k) => !k.includes('?')) || '';
  })();

  // Keep the drop-down holding the current page open; the user can open or
  // close the others freely.
  const [openKeys, setOpenKeys] = useState<string[]>([]);
  useEffect(() => {
    const parent = submenuOf(selectedKey);
    if (parent) setOpenKeys((prev) => (prev.includes(parent) ? prev : [...prev, parent]));
  }, [selectedKey]);

  const userMenu = {
    items: [
      { key: 'profile', icon: <UserOutlined />, label: `${user?.full_name} (${user?.role})`, disabled: true },
      { type: 'divider' as const },
      { key: 'logout', icon: <LogoutOutlined />, label: 'Logout', danger: true },
    ],
    onClick: ({ key }: { key: string }) => {
      if (key === 'logout') {
        logout();
        navigate('/login');
      }
    },
  };

  return (
    <Layout style={{ minHeight: '100vh' }}>
      {/* Mobile: Drawer sidebar */}
      {isMobile ? (
        <Drawer
          placement="left"
          open={drawerOpen}
          onClose={() => setDrawerOpen(false)}
          width={260}
          styles={{ body: { padding: 0 } }}
          closeIcon={<CloseOutlined />}
          title={
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <img src="/logo.png" alt="Logo" style={{ height: 36, width: 36, objectFit: 'contain' }} />
              <Typography.Title level={5} style={{ margin: 0 }}>Mrunal Printers</Typography.Title>
            </div>
          }
        >
          <Menu
            mode="inline"
            selectedKeys={[selectedKey]}
            {...(collapsed && !isMobile ? {} : { openKeys, onOpenChange: (keys: string[]) => setOpenKeys(keys) })}
            items={menuItems}
            onClick={({ key }) => navigate(key)}
            style={{ border: 'none' }}
          />
        </Drawer>
      ) : (
        /* Desktop: Fixed sidebar */
        <Sider
          trigger={null}
          collapsible
          collapsed={collapsed}
          width={240}
          style={{
            borderRight: '1px solid',
            borderColor: isDark ? '#3a3a3a' : '#E8DDD0',
            position: 'fixed',
            left: 0,
            top: 0,
            bottom: 0,
            zIndex: 10,
            overflow: 'auto',
          }}
        >
          <div
            style={{
              height: 64,
              display: 'flex',
              alignItems: 'center',
              justifyContent: collapsed ? 'center' : 'flex-start',
              padding: collapsed ? '0' : '0 20px',
              borderBottom: '1px solid',
              borderColor: isDark ? '#3a3a3a' : '#E8DDD0',
            }}
          >
            <img src="/logo.png" alt="Logo" style={{ height: 40, width: 40, objectFit: 'contain' }} />
            {!collapsed && (
              <Typography.Title level={5} style={{ margin: '0 0 0 10px', whiteSpace: 'nowrap' }}>
                Mrunal Printers
              </Typography.Title>
            )}
          </div>
          <Menu
            mode="inline"
            selectedKeys={[selectedKey]}
            {...(collapsed && !isMobile ? {} : { openKeys, onOpenChange: (keys: string[]) => setOpenKeys(keys) })}
            items={menuItems}
            onClick={({ key }) => navigate(key)}
            style={{ border: 'none', marginTop: 8 }}
          />
        </Sider>
      )}

      <Layout style={{ marginLeft: isMobile ? 0 : (collapsed ? 80 : 240), transition: 'margin-left 0.2s' }}>
        <Header
          style={{
            padding: '0 16px',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            borderBottom: '1px solid',
            borderColor: isDark ? '#3a3a3a' : '#E8DDD0',
            position: 'sticky',
            top: 0,
            zIndex: 9,
            height: 64,
          }}
        >
          <Button
            type="text"
            icon={isMobile ? <MenuUnfoldOutlined /> : (collapsed ? <MenuUnfoldOutlined /> : <MenuFoldOutlined />)}
            onClick={() => isMobile ? setDrawerOpen(true) : setCollapsed(!collapsed)}
            style={{ fontSize: 16 }}
          />
          <div style={{ display: 'flex', alignItems: 'center', gap: isMobile ? 8 : 16 }}>
            <Popover
              content={notificationContent}
              trigger="click"
              open={notifOpen}
              onOpenChange={setNotifOpen}
              placement="bottomRight"
              arrow={false}
            >
              <Badge count={unreadCount} size="small" offset={[-2, 2]}>
                <Button type="text" icon={<BellOutlined />} style={{ fontSize: 18 }} />
              </Badge>
            </Popover>
            <Button
              type="text"
              icon={isDark ? <SunOutlined /> : <MoonOutlined />}
              onClick={toggleTheme}
              style={{ fontSize: 18 }}
              title={isDark ? 'Switch to light mode' : 'Switch to dark mode'}
            />
            <Dropdown menu={userMenu} placement="bottomRight">
              <div style={{ cursor: 'pointer', display: 'flex', alignItems: 'center', gap: 8 }}>
                <Avatar style={{ background: '#8B6F47' }} icon={<UserOutlined />} />
                {!isMobile && <span style={{ fontWeight: 500 }}>{user?.full_name}</span>}
              </div>
            </Dropdown>
          </div>
        </Header>

        <Content style={{ margin: isMobile ? 12 : 24, minHeight: 280 }}>
          <div className="page-container">
            <Outlet />
          </div>
        </Content>
      </Layout>
    </Layout>
  );
}
