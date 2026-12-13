import { useState, useEffect } from 'react';
import { Table, Button, Card, Typography, Space, Tag, Select, message, Grid, List, Dropdown, Modal, Input, Segmented } from 'antd';
import {
  PlusOutlined,
  CheckOutlined,
  CloseOutlined,
  TrophyOutlined,
  FilePdfOutlined,
  EyeOutlined,
  MoreOutlined,
  FileTextOutlined,
  ShareAltOutlined,
  CopyOutlined,
  WhatsAppOutlined,
  MailOutlined,
  WalletOutlined,
  SwapRightOutlined,
} from '@ant-design/icons';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { ordersApi } from '../../api/orders';
import type { Order } from '../../types';
import { DraftEmailModal, PaymentSummary, RecordPaymentModal } from './PurchaseOrderDialogs';
import dayjs from 'dayjs';

const { useBreakpoint } = Grid;

// The ?type= the order form and sidebar use: enquiries have their own.
const typeOf = (r: Order) => (r.status === 'enquiry' ? 'enquiry' : r.order_type);

const statusLabel = (r: Order) =>
  r.order_type === 'purchase' && r.status === 'completed' ? 'COMPLETED & PAID' : r.status.toUpperCase();

const statusColors: Record<string, string> = {
  enquiry: 'gold',
  draft: 'default',
  confirmed: 'processing',
  completed: 'success',
  cancelled: 'error',
  placed: 'processing',
  received: 'success',
};

export default function OrderList() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [page, setPage] = useState(1);
  const [orderType, setOrderType] = useState<string | undefined>();
  const [status, setStatus] = useState<string | undefined>();
  const [customerId, setCustomerId] = useState<number | undefined>();
  const navigate = useNavigate();
  const screens = useBreakpoint();
  const isMobile = !screens.md;
  const { can } = useAuth();
  const canManage = can('orders.manage');
  const canCancel = can('records.cancel');
  const showMoney = can('financials.view');
  const canPay = can('financials.manage');
  const canBill = can('billing.view');
  const canSeeJobs = can('jobs.view_all');
  const canMakeJobs = can('jobs.manage');

  useEffect(() => {
    const cid = searchParams.get('customer_id');
    if (cid) setCustomerId(Number(cid));
    // The sidebar links to /orders?type=sale and /orders?type=purchase so the
    // Sales and Purchasing groups each land on their own subset.
    // /orders?type=enquiry lists the sales enquiries.
    const t = searchParams.get('type');
    setOrderType(t === 'sale' || t === 'purchase' || t === 'enquiry' ? t : undefined);
    setPage(1);
  }, [searchParams]);
  const queryClient = useQueryClient();

  const viewEnquiries = orderType === 'enquiry';
  const { data, isLoading } = useQuery({
    queryKey: ['orders', page, orderType, status, customerId],
    queryFn: () =>
      ordersApi.list({
        page,
        page_size: 20,
        order_type: viewEnquiries ? 'sale' : orderType,
        status: viewEnquiries ? 'enquiry' : status,
        customer_id: customerId,
      }),
  });

  const invalidateUnified = () => {
    queryClient.invalidateQueries({ queryKey: ['orders'] });
    queryClient.invalidateQueries({ queryKey: ['order'] });
    queryClient.invalidateQueries({ queryKey: ['orders-for-job'] });
    queryClient.invalidateQueries({ queryKey: ['order-for-job'] });
    queryClient.invalidateQueries({ queryKey: ['jobs'] });
    queryClient.invalidateQueries({ queryKey: ['job'] });
  };

  const confirmMut = useMutation({
    mutationFn: ordersApi.confirm,
    onSuccess: (_d, _v, _ctx) => { message.success('Order confirmed'); invalidateUnified(); },
    onError: (e: any) => message.error(e.response?.data?.detail || 'Failed'),
  });
  const convertMut = useMutation({
    mutationFn: ordersApi.convert,
    onSuccess: (o) => {
      message.success(`Enquiry #${o.order_number} is now a draft order. Confirm it from Sales Orders.`);
      invalidateUnified();
    },
    onError: (e: any) => message.error(e.response?.data?.detail || 'Failed'),
  });
  const receiveMut = useMutation({
    mutationFn: ordersApi.receive,
    onSuccess: () => { message.success('Order received — stock updated'); invalidateUnified(); },
    onError: (e: any) => message.error(e.response?.data?.detail || 'Failed'),
  });
  const completeMut = useMutation({
    mutationFn: ordersApi.complete,
    onSuccess: (o) => {
      message.success(o.order_type === 'purchase' ? 'Purchase order completed and paid' : 'Order completed');
      invalidateUnified();
    },
    onError: (e: any) => message.error(e.response?.data?.detail || 'Failed'),
  });

  // ── Purchase order actions ──
  const [paymentOrder, setPaymentOrder] = useState<Order | null>(null);
  const [emailOrder, setEmailOrder] = useState<Order | null>(null);
  const isPurchaseView = orderType === 'purchase';

  const openPurchaseOrderPdf = async (order: Order) => {
    // Opened before the request so popup blockers allow it.
    const win = window.open('', '_blank');
    try {
      const blob = await ordersApi.purchaseOrderPdf(order.id);
      const url = window.URL.createObjectURL(new Blob([blob], { type: 'application/pdf' }));
      if (win) win.location.href = url;
      else window.open(url, '_blank');
    } catch {
      win?.close();
      message.error('Failed to generate the purchase order PDF');
    }
  };
  const cancelMut = useMutation({
    mutationFn: ordersApi.cancel,
    onSuccess: () => { message.success('Order cancelled'); invalidateUnified(); },
  });

  // ── Share order ──
  const [shareInfo, setShareInfo] = useState<{ url: string; orderNumber: number; customerName?: string | null } | null>(null);
  const [sharing, setSharing] = useState(false);

  const handleShare = async (order: Order) => {
    setSharing(true);
    try {
      const res = await ordersApi.share(order.id);
      const url = `${window.location.origin}/track/${res.share_token}`;
      setShareInfo({ url, orderNumber: res.order_number, customerName: order.customer_name });
    } catch (e: any) {
      message.error(e?.response?.data?.detail || 'Failed to create share link');
    } finally {
      setSharing(false);
    }
  };

  const copyShareLink = async () => {
    if (!shareInfo) return;
    try {
      await navigator.clipboard.writeText(shareInfo.url);
      message.success('Tracking link copied');
    } catch {
      message.error('Could not copy — please copy manually');
    }
  };

  const whatsappShare = () => {
    if (!shareInfo) return;
    const greeting = shareInfo.customerName ? `Hello ${shareInfo.customerName},` : 'Hello,';
    const text = `${greeting}\n\nYou can track your order #${shareInfo.orderNumber} from Mrunal Printers here:\n${shareInfo.url}`;
    window.open(`https://wa.me/?text=${encodeURIComponent(text)}`, '_blank');
  };

  const handleDownloadInvoice = async (order: Order) => {
    try {
      const blob = await ordersApi.downloadInvoice(order.id);
      const url = window.URL.createObjectURL(new Blob([blob], { type: 'application/pdf' }));
      const a = document.createElement('a');
      a.href = url;
      a.download = `Invoice_Order-${order.order_number}.pdf`;
      a.click();
      window.URL.revokeObjectURL(url);
    } catch {
      message.error('Failed to generate invoice');
    }
  };

  const columns = [
    { title: '#', dataIndex: 'order_number', width: 60 },
    {
      title: 'Type',
      dataIndex: 'order_type',
      width: 80,
      render: (v: string) => <Tag color={v === 'sale' ? 'blue' : 'purple'}>{v.toUpperCase()}</Tag>,
    },
    {
      title: 'PO No.',
      dataIndex: 'po_number',
      width: 100,
      render: (v: string | null) => v || '—',
    },
    {
      title: isPurchaseView ? 'Supplier' : 'Customer',
      key: 'party',
      render: (_: unknown, r: Order) => r.customer_name || r.supplier_name || '—',
    },
    ...(isPurchaseView ? [] : [{
      title: 'Paper Type',
      dataIndex: 'paper_type',
      width: 100,
      render: (v: string | null) => v || '—',
    },
    {
      title: 'GSM',
      dataIndex: 'gsm',
      width: 60,
      render: (v: number | null) => v ?? '—',
    },
    {
      title: 'Qty',
      dataIndex: 'qty',
      width: 70,
      align: 'right' as const,
      render: (v: number | null) => v?.toLocaleString('en-IN') ?? '—',
    },
    {
      title: 'Sheets',
      dataIndex: 'sheet_quantity',
      width: 70,
      align: 'right' as const,
      render: (v: number | null) => v?.toLocaleString('en-IN') ?? '—',
    }]),
    ...(showMoney ? [{
      title: 'Total',
      dataIndex: 'total',
      width: 100,
      align: 'right' as const,
      render: (v: number) => `₹${v.toLocaleString('en-IN')}`,
    }] : []),
    ...(isPurchaseView && showMoney ? [{
      title: 'Payment Recorded',
      key: 'payment',
      width: 190,
      render: (_: unknown, r: Order) => <PaymentSummary order={r} />,
    }] : []),
    {
      title: 'Date',
      dataIndex: 'order_date',
      width: 110,
      render: (d: string) => dayjs(d).format('DD MMM YYYY'),
    },
    {
      title: 'Status',
      dataIndex: 'status',
      width: 100,
      render: (s: string, r: Order) => <Tag color={statusColors[s]}>{statusLabel(r)}</Tag>,
    },
    {
      title: 'Actions',
      key: 'actions',
      width: 300,
      render: (_: unknown, r: Order) => (
        <Space size="small" wrap>
          <Button size="small" icon={<EyeOutlined />} onClick={() => navigate(`/orders/${r.id}/edit?type=${typeOf(r)}`)}>Details</Button>
          {r.print_job_id && canSeeJobs && (
            <Button size="small" icon={<FileTextOutlined />} onClick={() => navigate(`/jobs/${r.print_job_id}/edit`)}>
              View Job
            </Button>
          )}
          {r.order_type === 'sale' && r.status === 'confirmed' && !r.print_job_id && canMakeJobs && (
            <Button size="small" icon={<PlusOutlined />} onClick={() => navigate(`/jobs/new?order_id=${r.id}`)}>
              Create Job
            </Button>
          )}
          {canManage && r.status === 'enquiry' && (
            <>
              <Button size="small" type="primary" icon={<SwapRightOutlined />} loading={convertMut.isPending} onClick={() => convertMut.mutate(r.id)}>
                Convert to Order
              </Button>
              {canCancel && (
                <Button size="small" danger icon={<CloseOutlined />} onClick={() => cancelMut.mutate(r.id)}>Cancel</Button>
              )}
            </>
          )}
          {canManage && r.status === 'draft' && (
            <>
              <Button size="small" type="primary" icon={<CheckOutlined />} onClick={() => confirmMut.mutate(r.id)}>
                {r.order_type === 'purchase' ? 'Place' : 'Confirm'}
              </Button>
              {canCancel && (
                <Button size="small" danger icon={<CloseOutlined />} onClick={() => cancelMut.mutate(r.id)}>Cancel</Button>
              )}
            </>
          )}
          {canManage && r.status === 'placed' && (
            <>
              <Button size="small" type="primary" icon={<CheckOutlined />} style={{ background: '#52c41a' }} onClick={() => receiveMut.mutate(r.id)}>Receive</Button>
              {canCancel && (
                <Button size="small" danger icon={<CloseOutlined />} onClick={() => cancelMut.mutate(r.id)}>Cancel</Button>
              )}
            </>
          )}
          {canManage && r.status === 'confirmed' && (
            <>
              <Button size="small" type="primary" icon={<TrophyOutlined />} style={{ background: '#52c41a' }} onClick={() => completeMut.mutate(r.id)}>Complete</Button>
              {canCancel && (
                <Button size="small" danger icon={<CloseOutlined />} onClick={() => cancelMut.mutate(r.id)}>Cancel</Button>
              )}
            </>
          )}
          {r.order_type === 'purchase' && r.status === 'received' && canPay && r.balance_due != null && r.balance_due > 0 && (
            <Button size="small" type="primary" icon={<WalletOutlined />} onClick={() => setPaymentOrder(r)}>Record Payment</Button>
          )}
          {r.order_type === 'purchase' && r.status === 'received' && canManage && r.balance_due != null && r.balance_due <= 0 && (
            <Button size="small" type="primary" icon={<TrophyOutlined />} style={{ background: '#52c41a' }} onClick={() => completeMut.mutate(r.id)}>
              Complete &amp; Paid
            </Button>
          )}
          {r.order_type === 'purchase' && showMoney && (r.status === 'completed' || (r.status === 'received' && r.payments.length > 0)) && (
            <Button size="small" icon={<WalletOutlined />} onClick={() => setPaymentOrder(r)}>Payments</Button>
          )}
          {r.order_type === 'purchase' && r.status !== 'cancelled' && (
            <>
              <Button size="small" icon={<FilePdfOutlined />} onClick={() => openPurchaseOrderPdf(r)}>PDF</Button>
              <Button size="small" icon={<MailOutlined />} onClick={() => setEmailOrder(r)}>Draft Email</Button>
            </>
          )}
          {r.order_type === 'sale' && r.status !== 'cancelled' && r.status !== 'enquiry' && canBill && (
            <Button
              size="small"
              icon={<FilePdfOutlined />}
              onClick={() => navigate(`/billing?order_number=${r.order_number}`)}
            >
              Invoice
            </Button>
          )}
          {r.order_type === 'sale' && r.status !== 'enquiry' && canManage && (
            <Button
              size="small"
              icon={<ShareAltOutlined />}
              loading={sharing}
              onClick={() => handleShare(r)}
            >
              Share
            </Button>
          )}
        </Space>
      ),
    },
  ];

  const renderMobileItem = (r: Order) => {
    const items: { key: string; label: React.ReactNode; danger?: boolean; onClick: () => void }[] = [];
    if (r.print_job_id && canSeeJobs) {
      items.push({ key: 'view-job', label: <span><FileTextOutlined /> View Job Card</span>, onClick: () => navigate(`/jobs/${r.print_job_id}/edit`) });
    }
    if (canManage && r.status === 'enquiry') {
      items.push({ key: 'convert', label: <span><SwapRightOutlined /> Convert to Order</span>, onClick: () => convertMut.mutate(r.id) });
      if (canCancel) {
        items.push({ key: 'cancel', label: <span><CloseOutlined /> Cancel</span>, danger: true, onClick: () => cancelMut.mutate(r.id) });
      }
    } else if (canManage && r.status === 'draft') {
      items.push({
        key: 'confirm',
        label: <span><CheckOutlined /> {r.order_type === 'purchase' ? 'Place' : 'Confirm'}</span>,
        onClick: () => confirmMut.mutate(r.id),
      });
      if (canCancel) {
        items.push({ key: 'cancel', label: <span><CloseOutlined /> Cancel</span>, danger: true, onClick: () => cancelMut.mutate(r.id) });
      }
    } else if (canManage && r.status === 'placed') {
      items.push({ key: 'receive', label: <span><CheckOutlined /> Receive</span>, onClick: () => receiveMut.mutate(r.id) });
      if (canCancel) {
        items.push({ key: 'cancel', label: <span><CloseOutlined /> Cancel</span>, danger: true, onClick: () => cancelMut.mutate(r.id) });
      }
    } else if (canManage && r.status === 'confirmed') {
      items.push({ key: 'complete', label: <span><TrophyOutlined /> Complete</span>, onClick: () => completeMut.mutate(r.id) });
      if (canCancel) {
        items.push({ key: 'cancel', label: <span><CloseOutlined /> Cancel</span>, danger: true, onClick: () => cancelMut.mutate(r.id) });
      }
    } else if (r.order_type === 'purchase' && r.status === 'received' && showMoney) {
      if (r.balance_due != null && r.balance_due > 0) {
        if (canPay)
        items.push({ key: 'payment', label: <span><WalletOutlined /> Record Payment</span>, onClick: () => setPaymentOrder(r) });
      } else {
        items.push({ key: 'complete', label: <span><TrophyOutlined /> Complete &amp; Paid</span>, onClick: () => completeMut.mutate(r.id) });
        items.push({ key: 'payments', label: <span><WalletOutlined /> Payments</span>, onClick: () => setPaymentOrder(r) });
      }
    } else if (r.order_type === 'purchase' && r.status === 'completed' && showMoney) {
      items.push({ key: 'payments', label: <span><WalletOutlined /> Payments</span>, onClick: () => setPaymentOrder(r) });
    }
    if (r.order_type === 'purchase' && r.status !== 'cancelled') {
      items.push({ key: 'po-pdf', label: <span><FilePdfOutlined /> PDF</span>, onClick: () => openPurchaseOrderPdf(r) });
      items.push({ key: 'po-email', label: <span><MailOutlined /> Draft Email</span>, onClick: () => setEmailOrder(r) });
    }
    if (r.order_type === 'sale') {
      if (r.status !== 'cancelled' && r.status !== 'enquiry' && canBill) {
        items.push({ key: 'invoice', label: <span><FilePdfOutlined /> Invoice</span>, onClick: () => navigate(`/billing?order_number=${r.order_number}`) });
      }
      if (canManage && r.status !== 'enquiry') items.push({ key: 'share', label: <span><ShareAltOutlined /> Share Tracking Link</span>, onClick: () => handleShare(r) });
    }
    return (
      <List.Item style={{ padding: 0, border: 'none', marginBottom: 8 }}>
        <Card
          size="small"
          style={{ width: '100%' }}
          bodyStyle={{ padding: 12 }}
          onClick={() => navigate(`/orders/${r.id}/edit?type=${typeOf(r)}`)}
          hoverable
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 8 }}>
            <div style={{ minWidth: 0, flex: 1 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                <Typography.Text strong>#{r.order_number}</Typography.Text>
                <Tag color={r.order_type === 'sale' ? 'blue' : 'purple'} style={{ margin: 0 }}>
                  {r.order_type.toUpperCase()}
                </Tag>
                <Tag color={statusColors[r.status]} style={{ margin: 0 }}>
                  {statusLabel(r)}
                </Tag>
              </div>
              <div style={{ fontSize: 14, fontWeight: 500, marginTop: 4, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                {r.customer_name || r.supplier_name || '—'}
              </div>
              <div style={{ fontSize: 12, color: '#8c8c8c', marginTop: 4, display: 'flex', flexWrap: 'wrap', gap: 8 }}>
                <span>{dayjs(r.order_date).format('DD MMM YYYY')}</span>
                {r.paper_type && <span>• {r.paper_type}{r.gsm ? ` ${r.gsm}gsm` : ''}</span>}
                {r.qty && <span>• Qty {r.qty.toLocaleString('en-IN')}</span>}
              </div>
              {showMoney && (
              <div style={{ fontSize: 15, fontWeight: 600, marginTop: 6, color: '#1890ff' }}>
                ₹{r.total.toLocaleString('en-IN')}
              </div>
              )}
              {showMoney && r.order_type === 'purchase' && (r.status === 'received' || r.status === 'completed') && (
                <div style={{ marginTop: 6 }} onClick={(e) => e.stopPropagation()}>
                  <PaymentSummary order={r} />
                </div>
              )}
            </div>
            <Dropdown
              trigger={['click']}
              menu={{
                items: items.map((it) => ({ key: it.key, label: it.label, danger: it.danger })),
                onClick: ({ key, domEvent }) => {
                  domEvent.stopPropagation();
                  items.find((i) => i.key === key)?.onClick();
                },
              }}
            >
              <Button
                size="small"
                type="text"
                icon={<MoreOutlined />}
                onClick={(e) => e.stopPropagation()}
              />
            </Dropdown>
          </div>
        </Card>
      </List.Item>
    );
  };

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16, flexWrap: 'wrap', gap: 8 }}>
        <Typography.Title level={4} style={{ margin: 0 }}>
          {viewEnquiries ? 'Enquiries' : orderType === 'sale' ? 'Sales Orders' : orderType === 'purchase' ? 'Purchase Orders' : 'Orders'}
        </Typography.Title>
        {canManage && (
          <Space wrap>
            {orderType === 'purchase' ? (
              <Button type="primary" icon={<PlusOutlined />} onClick={() => navigate('/orders/new?type=purchase')}>
                {isMobile ? 'New' : 'New Purchase Order'}
              </Button>
            ) : (
              <>
                <Button type="primary" icon={<PlusOutlined />} onClick={() => navigate('/orders/new?type=sale')}>
                  New Order
                </Button>
                <Button icon={<PlusOutlined />} onClick={() => navigate('/orders/new?type=enquiry')}>
                  Enquiry
                </Button>
              </>
            )}
          </Space>
        )}
      </div>
      <Card bodyStyle={{ padding: isMobile ? 12 : 0 }}>
        <div
          style={{
            padding: isMobile ? '0 0 12px' : '16px 16px 0',
            display: 'flex',
            gap: 8,
            flexWrap: 'wrap',
          }}
        >
          {orderType !== 'purchase' && (
            <Segmented
              value={viewEnquiries ? 'enquiry' : 'sale'}
              // Goes through the URL (the effect above picks it up) so the sidebar highlight follows.
              onChange={(v) => setSearchParams((p) => { p.set('type', String(v)); return p; })}
              options={[
                { label: 'Orders', value: 'sale' },
                { label: 'Enquiries', value: 'enquiry' },
              ]}
            />
          )}
          {!viewEnquiries && <Select
            placeholder="All Statuses"
            allowClear
            onChange={(v) => { setStatus(v); setPage(1); }}
            style={{ width: isMobile ? '48%' : 140, minWidth: 120 }}
            options={[
              { label: 'Draft', value: 'draft' },
              { label: 'Confirmed', value: 'confirmed' },
              { label: 'Placed', value: 'placed' },
              { label: 'Received', value: 'received' },
              { label: 'Completed', value: 'completed' },
              { label: 'Cancelled', value: 'cancelled' },
            ]}
          />}
        </div>
        {isMobile ? (
          <List
            loading={isLoading}
            dataSource={data?.items || []}
            renderItem={renderMobileItem}
            pagination={{
              current: page,
              total: data?.total || 0,
              pageSize: 20,
              onChange: setPage,
              showSizeChanger: false,
              simple: true,
              align: 'center',
            }}
            locale={{ emptyText: viewEnquiries ? 'No enquiries' : 'No orders' }}
          />
        ) : (
          <Table
            dataSource={data?.items || []}
            columns={columns}
            rowKey="id"
            loading={isLoading}
            scroll={{ x: 1400 }}
            pagination={{
              current: page,
              total: data?.total || 0,
              pageSize: 20,
              onChange: setPage,
              showTotal: (t) => `${t} ${viewEnquiries ? 'enquiries' : 'orders'}`,
            }}
            style={{ marginTop: 8 }}
          />
        )}
      </Card>

      <RecordPaymentModal
        order={paymentOrder}
        canDelete={canCancel && canPay}
        canRecord={canPay}
        onClose={() => setPaymentOrder(null)}
        onChanged={() => invalidateUnified()}
      />
      <DraftEmailModal order={emailOrder} onClose={() => setEmailOrder(null)} />

      <Modal
        title={<span><ShareAltOutlined /> Share Order Tracking</span>}
        open={!!shareInfo}
        onCancel={() => setShareInfo(null)}
        footer={null}
        width={isMobile ? '94%' : 480}
      >
        {shareInfo && (
          <Space direction="vertical" style={{ width: '100%' }} size={12}>
            <Typography.Paragraph type="secondary" style={{ marginBottom: 0 }}>
              Share this link with <b>{shareInfo.customerName || 'the customer'}</b> to let them
              track <b>Order #{shareInfo.orderNumber}</b> without logging in.
            </Typography.Paragraph>
            <Input.TextArea value={shareInfo.url} readOnly autoSize />
            <Space wrap style={{ width: '100%' }}>
              <Button icon={<CopyOutlined />} onClick={copyShareLink} block={isMobile}>Copy Link</Button>
              <Button
                type="primary"
                icon={<WhatsAppOutlined />}
                style={{ background: '#25D366', borderColor: '#25D366' }}
                onClick={whatsappShare}
                block={isMobile}
              >
                Share on WhatsApp
              </Button>
              <Button icon={<EyeOutlined />} onClick={() => window.open(shareInfo.url, '_blank')} block={isMobile}>
                Preview
              </Button>
            </Space>
          </Space>
        )}
      </Modal>
    </div>
  );
}
