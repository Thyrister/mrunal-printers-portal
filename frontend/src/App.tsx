import React, { Suspense } from 'react';
import { Routes, Route, Navigate } from 'react-router-dom';
import { Spin } from 'antd';
import { useAuth } from './context/AuthContext';
import type { PermissionKey } from './types';
import ErrorBoundary from './components/ErrorBoundary';
import AppLayout from './components/Layout';
import Login from './pages/Login';

// Lazy-load all page components for code splitting
const Dashboard = React.lazy(() => import('./pages/Dashboard'));
const CustomerList = React.lazy(() => import('./pages/customers/CustomerList'));
const CustomerForm = React.lazy(() => import('./pages/customers/CustomerForm'));
const SupplierList = React.lazy(() => import('./pages/suppliers/SupplierList'));
const SupplierForm = React.lazy(() => import('./pages/suppliers/SupplierForm'));
const OrderList = React.lazy(() => import('./pages/orders/OrderList'));
const OrderForm = React.lazy(() => import('./pages/orders/OrderForm'));
const JobList = React.lazy(() => import('./pages/jobs/JobList'));
const JobForm = React.lazy(() => import('./pages/jobs/JobForm'));
const DeliveryList = React.lazy(() => import('./pages/jobs/DeliveryList'));
const Inventory = React.lazy(() => import('./pages/inventory/Inventory'));
const Billing = React.lazy(() => import('./pages/billing/Billing'));
const InvoiceEdit = React.lazy(() => import('./pages/billing/InvoiceEdit'));
const Settings = React.lazy(() => import('./pages/settings/Settings'));
const ActivityLogs = React.lazy(() => import('./pages/ActivityLogs'));
const WorkReports = React.lazy(() => import('./pages/reports/WorkReports'));
const CostCalculator = React.lazy(() => import('./pages/cost-calculator/CostCalculator'));
const NotificationsPage = React.lazy(() => import('./pages/notifications/NotificationsPage'));
const DayEnd = React.lazy(() => import('./pages/dayEnd/DayEnd'));
const OrderTrack = React.lazy(() => import('./pages/public/OrderTrack'));

const PageLoader = () => (
  <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', height: '60vh' }}>
    <Spin size="large" />
  </div>
);

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth();
  if (loading) return <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', height: '100vh' }}><Spin size="large" /></div>;
  if (!user) return <Navigate to="/login" replace />;
  return <>{children}</>;
}

/** Where a user lands: the first screen their permissions allow. */
const HOME_ROUTES: [PermissionKey, string][] = [
  ['dashboard.view', '/'],
  ['jobs.view_all', '/jobs'],
  ['orders.view', '/orders?type=sale'],
  ['customers.view', '/customers'],
  ['inventory.view', '/inventory'],
  ['suppliers.view', '/suppliers'],
  ['billing.view', '/billing'],
];

function homeFor(can: (p: PermissionKey) => boolean): string {
  return HOME_ROUTES.find(([permission]) => can(permission))?.[1] ?? '/jobs';
}

/** Show the page only to users holding every listed permission; others go to their home screen. */
function PermissionGuard({ children, need }: { children: React.ReactNode; need: PermissionKey[] }) {
  const { user, can } = useAuth();
  if (!user) return <Navigate to="/login" replace />;
  if (!need.every(can)) return <Navigate to={homeFor(can)} replace />;
  return <>{children}</>;
}

export default function App() {
  return (
    <ErrorBoundary>
      <Suspense fallback={<PageLoader />}>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route path="/track/:token" element={<OrderTrack />} />
          <Route
            element={
              <ProtectedRoute>
                <AppLayout />
              </ProtectedRoute>
            }
          >
            <Route path="/" element={<PermissionGuard need={['dashboard.view']}><Dashboard /></PermissionGuard>} />
            <Route path="/customers" element={<PermissionGuard need={['customers.view']}><CustomerList /></PermissionGuard>} />
            <Route path="/customers/new" element={<PermissionGuard need={['customers.manage']}><CustomerForm /></PermissionGuard>} />
            <Route path="/customers/:id/edit" element={<PermissionGuard need={['customers.manage']}><CustomerForm /></PermissionGuard>} />
            <Route path="/suppliers" element={<PermissionGuard need={['suppliers.view']}><SupplierList /></PermissionGuard>} />
            <Route path="/suppliers/new" element={<PermissionGuard need={['suppliers.manage']}><SupplierForm /></PermissionGuard>} />
            <Route path="/suppliers/:id/edit" element={<PermissionGuard need={['suppliers.manage']}><SupplierForm /></PermissionGuard>} />
            <Route path="/orders" element={<PermissionGuard need={['orders.view']}><OrderList /></PermissionGuard>} />
            <Route path="/orders/new" element={<PermissionGuard need={['orders.manage']}><OrderForm /></PermissionGuard>} />
            <Route path="/orders/:id/edit" element={<PermissionGuard need={['orders.view']}><OrderForm /></PermissionGuard>} />
        <Route path="/jobs" element={<JobList />} />
        <Route path="/delivery" element={<PermissionGuard need={['jobs.view_all']}><DeliveryList /></PermissionGuard>} />
        <Route path="/jobs/new" element={<PermissionGuard need={['jobs.manage']}><JobForm /></PermissionGuard>} />
        <Route path="/jobs/:id/edit" element={<JobForm />} />
        <Route path="/jobs/:id/view" element={<JobForm />} />
        <Route path="/inventory" element={<PermissionGuard need={['inventory.view']}><Inventory /></PermissionGuard>} />
        <Route path="/materials" element={<Navigate to="/inventory" replace />} />
        <Route path="/billing" element={<PermissionGuard need={['billing.view']}><Billing /></PermissionGuard>} />
        <Route path="/billing/:id/edit" element={<PermissionGuard need={['billing.view']}><InvoiceEdit /></PermissionGuard>} />
        <Route path="/settings" element={<Settings />} />
        <Route path="/notifications" element={<NotificationsPage />} />
        <Route path="/day-end" element={<DayEnd />} />
        <Route path="/activity-logs" element={<PermissionGuard need={['logs.view']}><ActivityLogs /></PermissionGuard>} />
        <Route path="/reports" element={<PermissionGuard need={['reports.view']}><WorkReports /></PermissionGuard>} />
        <Route path="/cost-calculator" element={<PermissionGuard need={['costing.use']}><CostCalculator /></PermissionGuard>} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
      </Suspense>
    </ErrorBoundary>
  );
}
