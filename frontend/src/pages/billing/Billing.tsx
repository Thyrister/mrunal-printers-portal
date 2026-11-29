import { useState, useEffect } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { Table, Card, Typography, Input, Select, DatePicker, Button, Space, Tag, message, Row, Col, Tooltip } from 'antd';
import { SearchOutlined, FilePdfOutlined, ShareAltOutlined, DownloadOutlined, EditOutlined } from '@ant-design/icons';
import { useQuery } from '@tanstack/react-query';
import { billingApi, type Invoice } from '../../api/billing';
import { customersApi } from '../../api/customers';
import dayjs from 'dayjs';

const statusColors: Record<string, string> = {
  draft: 'default',
  confirmed: 'processing',
  completed: 'success',
  cancelled: 'error',
};

export default function Billing() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState('');
  const [customerId, setCustomerId] = useState<number | undefined>();

  useEffect(() => {
    const cid = searchParams.get('customer_id');
    if (cid) setCustomerId(Number(cid));
    // Allow deep-link: /billing?order_number=123 to pre-filter by order number.
    const ord = searchParams.get('order_number');
    if (ord) setSearch(ord);
  }, [searchParams]);
  const [status, setStatus] = useState<string | undefined>();
  const [dateFrom, setDateFrom] = useState<string | undefined>();
  const [dateTo, setDateTo] = useState<string | undefined>();

  const { data: customers } = useQuery({
    queryKey: ['customers-all'],
    queryFn: () => customersApi.list({ page_size: 500 }),
  });

  const { data, isLoading } = useQuery({
    queryKey: ['billing-invoices', page, search, customerId, status, dateFrom, dateTo],
    queryFn: () =>
      billingApi.searchInvoices({
        search: search || undefined,
        customer_id: customerId,
        status,
        date_from: dateFrom,
        date_to: dateTo,
        page,
        page_size: 20,
      }),
  });

  const handleDownload = async (invoice: Invoice) => {
    try {
      const blob = await billingApi.downloadInvoicePdf(invoice.id);
      const url = window.URL.createObjectURL(new Blob([blob], { type: 'application/pdf' }));
      const a = document.createElement('a');
      a.href = url;
      a.download = `${invoice.invoice_number}.pdf`;
      a.click();
      window.URL.revokeObjectURL(url);
    } catch {
      message.error('Failed to download invoice');
    }
  };

  const handleView = async (invoice: Invoice) => {
    try {
      const blob = await billingApi.downloadInvoicePdf(invoice.id);
      const url = window.URL.createObjectURL(new Blob([blob], { type: 'application/pdf' }));
      window.open(url, '_blank');
    } catch {
      message.error('Failed to view invoice');
    }
  };

  const handleShare = async (invoice: Invoice) => {
    try {
      const blob = await billingApi.downloadInvoicePdf(invoice.id);
      const file = new File([blob], `${invoice.invoice_number}.pdf`, { type: 'application/pdf' });
      if (navigator.share && navigator.canShare({ files: [file] })) {
        await navigator.share({
          title: `Invoice ${invoice.invoice_number}`,
          text: `Invoice for ${invoice.customer_name || 'Customer'} - ₹${invoice.total.toLocaleString('en-IN')}`,
          files: [file],
        });
      } else {
        // Fallback: copy a shareable text to clipboard
        await navigator.clipboard.writeText(
          `Invoice: ${invoice.invoice_number}\nCustomer: ${invoice.customer_name}\nAmount: ₹${invoice.total.toLocaleString('en-IN')}\nDate: ${invoice.order_date ? dayjs(invoice.order_date).format('DD MMM YYYY') : '—'}`
        );
        message.success('Invoice details copied to clipboard');
      }
    } catch {
      message.error('Failed to share invoice');
    }
  };

  const columns = [
    {
      title: 'Invoice #',
      dataIndex: 'invoice_number',
      width: 140,
      render: (v: string) => <Typography.Text strong>{v}</Typography.Text>,
    },
    {
      title: 'Customer',
      dataIndex: 'customer_name',
      render: (v: string | null) => v || '—',
    },
    {
      title: 'PO No.',
      dataIndex: 'po_number',
      width: 120,
      render: (v: string | null) => v || '—',
    },
    {
      title: 'Date',
      dataIndex: 'order_date',
      width: 120,
      render: (d: string | null) => d ? dayjs(d).format('DD MMM YYYY') : '—',
    },
    {
      title: 'Billed Qty',
      dataIndex: 'billed_qty',
      width: 130,
      align: 'right' as const,
      render: (v: number | null, r: Invoice) =>
        v == null ? '—' : r.billed_from_ready_sheet ? (
          <Tooltip title={`Ready Sheet quantity from the job card (ordered ${r.ordered_qty?.toLocaleString('en-IN') ?? '—'})`}>
            <span>
              {v.toLocaleString('en-IN')} <Tag color="green" style={{ marginInlineEnd: 0 }}>Ready</Tag>
            </span>
          </Tooltip>
        ) : (
          <Tooltip title="Ordered quantity. Changes to the Ready Sheet quantity once Final Cutting is recorded.">
            <span>{v.toLocaleString('en-IN')}</span>
          </Tooltip>
        ),
    },
    {
      title: 'Subtotal',
      dataIndex: 'subtotal',
      width: 110,
      align: 'right' as const,
      render: (v: number) => `₹${v.toLocaleString('en-IN')}`,
    },
    {
      title: 'Tax',
      dataIndex: 'tax_amount',
      width: 90,
      align: 'right' as const,
      render: (v: number, r: Invoice) =>
        r.with_gst ? (
          <Tooltip title={`GST @ ${r.tax_rate}%`}>
            <span>₹{v.toLocaleString('en-IN')}</span>
          </Tooltip>
        ) : (
          <Tag style={{ marginInlineEnd: 0 }}>No GST</Tag>
        ),
    },
    {
      title: 'Total',
      dataIndex: 'total',
      width: 120,
      align: 'right' as const,
      render: (v: number) => <Typography.Text strong>₹{v.toLocaleString('en-IN')}</Typography.Text>,
    },
    {
      title: 'Status',
      dataIndex: 'status',
      width: 100,
      render: (s: string) => <Tag color={statusColors[s]}>{s.toUpperCase()}</Tag>,
    },
    {
      title: 'Actions',
      key: 'actions',
      width: 180,
      render: (_: unknown, r: Invoice) => (
        <Space size="small">
          <Button size="small" icon={<EditOutlined />} onClick={() => navigate(`/billing/${r.id}/edit`)} title="Edit Invoice">
            Edit
          </Button>
          <Button size="small" icon={<FilePdfOutlined />} onClick={() => handleView(r)} title="View PDF">
            View
          </Button>
          <Button size="small" icon={<DownloadOutlined />} onClick={() => handleDownload(r)} title="Download PDF" />
          <Button size="small" icon={<ShareAltOutlined />} onClick={() => handleShare(r)} title="Share" />
        </Space>
      ),
    },
  ];

  return (
    <div>
      <Typography.Title level={4} style={{ marginBottom: 16 }}>Billing & Invoices</Typography.Title>

      <Card style={{ marginBottom: 16 }}>
        <Row gutter={[12, 12]} align="bottom">
          <Col xs={24} sm={8}>
            <Typography.Text type="secondary" style={{ fontSize: 12, display: 'block', marginBottom: 4 }}>Search</Typography.Text>
            <Input
              placeholder="Customer name, PO #, or Order #"
              prefix={<SearchOutlined />}
              allowClear
              value={search}
              onChange={(e) => { setSearch(e.target.value); setPage(1); }}
            />
          </Col>
          <Col xs={24} sm={5}>
            <Typography.Text type="secondary" style={{ fontSize: 12, display: 'block', marginBottom: 4 }}>Customer</Typography.Text>
            <Select
              placeholder="All Customers"
              allowClear
              showSearch
              optionFilterProp="label"
              style={{ width: '100%' }}
              onChange={(v) => { setCustomerId(v); setPage(1); }}
              options={(customers?.items || []).map((c) => ({ label: c.name, value: c.id }))}
            />
          </Col>
          <Col xs={24} sm={4}>
            <Typography.Text type="secondary" style={{ fontSize: 12, display: 'block', marginBottom: 4 }}>Status</Typography.Text>
            <Select
              placeholder="All"
              allowClear
              style={{ width: '100%' }}
              onChange={(v) => { setStatus(v); setPage(1); }}
              options={[
                { label: 'Draft', value: 'draft' },
                { label: 'Confirmed', value: 'confirmed' },
                { label: 'Completed', value: 'completed' },
                { label: 'Cancelled', value: 'cancelled' },
              ]}
            />
          </Col>
          <Col xs={12} sm={3}>
            <Typography.Text type="secondary" style={{ fontSize: 12, display: 'block', marginBottom: 4 }}>From</Typography.Text>
            <DatePicker
              style={{ width: '100%' }}
              onChange={(d) => { setDateFrom(d ? d.toISOString() : undefined); setPage(1); }}
            />
          </Col>
          <Col xs={12} sm={3}>
            <Typography.Text type="secondary" style={{ fontSize: 12, display: 'block', marginBottom: 4 }}>To</Typography.Text>
            <DatePicker
              style={{ width: '100%' }}
              onChange={(d) => { setDateTo(d ? d.toISOString() : undefined); setPage(1); }}
            />
          </Col>
        </Row>
      </Card>

      <Card bodyStyle={{ padding: 0 }}>
        <Table
          dataSource={data?.items || []}
          columns={columns}
          rowKey="id"
          loading={isLoading}
          scroll={{ x: 1200 }}
          pagination={{
            current: page,
            total: data?.total || 0,
            pageSize: 20,
            onChange: setPage,
            showTotal: (t) => `${t} invoices`,
          }}
        />
      </Card>
    </div>
  );
}
