import React, { Suspense } from 'react';
import { Routes, Route, Navigate } from 'react-router-dom';
import { Spin } from 'antd';
import { useAuth } from './context/AuthContext';
import ErrorBoundary from './components/ErrorBoundary';
import AppLayout from './components/Layout';
import Login from './pages/Login';
import { FlowProvider } from './flow/FlowContext';
import { FLOW_ENABLED } from './flow/enabled';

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
const Inventory = React.lazy(() => import('./pages/inventory/Inventory'));
const Billing = React.lazy(() => import('./pages/billing/Billing'));
const InvoiceEdit = React.lazy(() => import('./pages/billing/InvoiceEdit'));
const Settings = React.lazy(() => import('./pages/settings/Settings'));
const ActivityLogs = React.lazy(() => import('./pages/ActivityLogs'));
const CostCalculator = React.lazy(() => import('./pages/cost-calculator/CostCalculator'));
const OrderTrack = React.lazy(() => import('./pages/public/OrderTrack'));

// ── Department-flow prototype (no login required) ──
// Marked pure so they drop out of the bundle when FLOW_ENABLED is false.
const FlowLayout = /* @__PURE__ */ React.lazy(() => import('./flow/FlowLayout'));
const FlowHome = /* @__PURE__ */ React.lazy(() => import('./flow/pages/FlowHome'));
const SalesList = /* @__PURE__ */ React.lazy(() => import('./flow/pages/SalesList'));
const SalesForm = /* @__PURE__ */ React.lazy(() => import('./flow/pages/SalesForm'));
const PlanningList = /* @__PURE__ */ React.lazy(() => import('./flow/pages/PlanningList'));
const PlanningDetail = /* @__PURE__ */ React.lazy(() => import('./flow/pages/PlanningDetail'));
const PurchasingList = /* @__PURE__ */ React.lazy(() => import('./flow/pages/PurchasingList'));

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

function RoleGuard({ children, allowed }: { children: React.ReactNode; allowed: string[] }) {
  const { user } = useAuth();
  if (!user || !allowed.includes(user.role)) return <Navigate to="/jobs" replace />;
  return <>{children}</>;
}

export default function App() {
  return (
    <ErrorBoundary>
      <Suspense fallback={<PageLoader />}>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route path="/track/:token" element={<OrderTrack />} />

          {/* New department flow — deliberately unauthenticated while the
              approach is being finalized. */}
          {FLOW_ENABLED && (
          <Route
            path="/flow"
            element={
              <FlowProvider>
                <FlowLayout />
              </FlowProvider>
            }
          >
            <Route index element={<FlowHome />} />
            <Route path="sales" element={<SalesList />} />
            <Route path="sales/new" element={<SalesForm />} />
            <Route path="sales/:id/edit" element={<SalesForm />} />
            <Route path="planning" element={<PlanningList />} />
            <Route path="planning/:id" element={<PlanningDetail />} />
            <Route path="purchasing" element={<PurchasingList />} />
          </Route>
          )}
          <Route
            element={
              <ProtectedRoute>
                <AppLayout />
              </ProtectedRoute>
            }
          >
            <Route path="/" element={<RoleGuard allowed={['super_admin','admin','manager']}><Dashboard /></RoleGuard>} />
            <Route path="/customers" element={<RoleGuard allowed={['super_admin','admin','manager']}><CustomerList /></RoleGuard>} />
            <Route path="/customers/new" element={<RoleGuard allowed={['super_admin','admin','manager']}><CustomerForm /></RoleGuard>} />
            <Route path="/customers/:id/edit" element={<RoleGuard allowed={['super_admin','admin','manager']}><CustomerForm /></RoleGuard>} />
            <Route path="/suppliers" element={<RoleGuard allowed={['super_admin','admin','manager']}><SupplierList /></RoleGuard>} />
            <Route path="/suppliers/new" element={<RoleGuard allowed={['super_admin','admin','manager']}><SupplierForm /></RoleGuard>} />
            <Route path="/suppliers/:id/edit" element={<RoleGuard allowed={['super_admin','admin','manager']}><SupplierForm /></RoleGuard>} />
            <Route path="/orders" element={<RoleGuard allowed={['super_admin','admin','manager']}><OrderList /></RoleGuard>} />
            <Route path="/orders/new" element={<RoleGuard allowed={['super_admin','admin','manager']}><OrderForm /></RoleGuard>} />
            <Route path="/orders/:id/edit" element={<RoleGuard allowed={['super_admin','admin','manager']}><OrderForm /></RoleGuard>} />
        <Route path="/jobs" element={<JobList />} />
        <Route path="/jobs/new" element={<RoleGuard allowed={['super_admin','admin','manager']}><JobForm /></RoleGuard>} />
        <Route path="/jobs/:id/edit" element={<JobForm />} />
        <Route path="/jobs/:id/view" element={<JobForm />} />
        <Route path="/inventory" element={<RoleGuard allowed={['super_admin','admin','manager']}><Inventory /></RoleGuard>} />
        <Route path="/materials" element={<Navigate to="/inventory" replace />} />
        <Route path="/billing" element={<RoleGuard allowed={['super_admin','admin','manager']}><Billing /></RoleGuard>} />
        <Route path="/billing/:id/edit" element={<RoleGuard allowed={['super_admin','admin','manager']}><InvoiceEdit /></RoleGuard>} />
        <Route path="/settings" element={<Settings />} />
        <Route path="/activity-logs" element={<RoleGuard allowed={['super_admin','admin']}><ActivityLogs /></RoleGuard>} />
        <Route path="/cost-calculator" element={<RoleGuard allowed={['super_admin','admin']}><CostCalculator /></RoleGuard>} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
      </Suspense>
    </ErrorBoundary>
  );
}
