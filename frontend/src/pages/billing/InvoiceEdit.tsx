import { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import {
  Alert, Card, Typography, Form, Input, InputNumber, Button, Space, Divider, Row, Col, message, Spin, Radio, Tag, Popconfirm,
} from 'antd';
import { PlusOutlined, DeleteOutlined, FilePdfOutlined, ArrowLeftOutlined, CheckCircleOutlined } from '@ant-design/icons';
import { useQueryClient } from '@tanstack/react-query';
import {
  billingApi, type CustomInvoiceRequest, type InvoicePrefill, type InvoiceItem, type IssuedInvoice,
} from '../../api/billing';
import { useAuth } from '../../context/AuthContext';
import { notifyMissingFields } from '../../utils/formValidation';

const lineAmount = (it?: Partial<InvoiceItem>) => Math.round((it?.qty || 0) * (it?.rate || 0) * 100) / 100;

const openPdf = (blob: Blob) => {
  const url = window.URL.createObjectURL(new Blob([blob], { type: 'application/pdf' }));
  window.open(url, '_blank');
};

// eslint-disable-next-line @typescript-eslint/no-explicit-any
const errorDetail = (e: any, fallback: string) => {
  const detail = e?.response?.data?.detail;
  return typeof detail === 'string' ? detail : fallback;
};

export default function InvoiceEdit() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { can } = useAuth();
  const canIssue = can('billing.manage');
  const [form] = Form.useForm();
  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [issuing, setIssuing] = useState(false);
  const [issued, setIssued] = useState<IssuedInvoice | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  // With GST: GST rows, GSTINs and bank details on the bill. Without GST: none of them.
  const [withGst, setWithGst] = useState(true);
  const [offerBoth, setOfferBoth] = useState(false);
  const [requestedGst, setRequestedGst] = useState<boolean | undefined>(undefined);

  useEffect(() => {
    if (!id) return;
    billingApi.getInvoicePrefill(Number(id), requestedGst).then((data: InvoicePrefill) => {
      setWithGst(data.with_gst);
      setOfferBoth(data.billing_options.length > 1);
      setIssued(data.invoice);
      form.setFieldsValue({
        seller_name: data.seller.name,
        seller_address: data.seller.address,
        seller_phone: data.seller.phone,
        seller_gstin: data.seller.gstin,
        seller_state: data.seller.state,
        seller_state_code: data.seller.state_code,
        seller_email: data.seller.email,
        seller_udyam: data.seller.udyam,
        buyer_name: data.buyer.name,
        buyer_address: data.buyer.address,
        buyer_phone: data.buyer.phone,
        buyer_email: data.buyer.email,
        buyer_gstin: data.buyer.gstin,
        buyer_state: data.buyer.state,
        buyer_state_code: data.buyer.state_code,
        invoice_number: data.meta.invoice_number,
        invoice_date: data.meta.invoice_date,
        po_number: data.meta.po_number,
        received_date: data.meta.received_date,
        deliver_by_date: data.meta.deliver_by_date,
        order_number: data.meta.order_number,
        items: data.items.length > 0 ? data.items : [{ description: '', hsn: '4901', qty: 1, rate: 0 }],
        tax_rate: data.tax_rate,
        notes: data.notes,
      });
      setLoading(false);
    }).catch(() => {
      message.error('Failed to load invoice data');
      setLoading(false);
    });
  }, [id, form, requestedGst, reloadKey]);

  const buildPayload = (values: Record<string, unknown>): CustomInvoiceRequest => {
    const items = values.items as InvoiceItem[];
    return {
        seller: {
          name: values.seller_name as string,
          address: values.seller_address as string,
          phone: values.seller_phone as string,
          gstin: values.seller_gstin as string,
          state: values.seller_state as string,
          state_code: values.seller_state_code as string,
          email: values.seller_email as string,
          udyam: values.seller_udyam as string || '',
        },
        buyer: {
          name: values.buyer_name as string,
          address: values.buyer_address as string,
          phone: values.buyer_phone as string,
          email: values.buyer_email as string,
          gstin: values.buyer_gstin as string,
          state: values.buyer_state as string,
          state_code: values.buyer_state_code as string,
        },
        meta: {
          invoice_number: values.invoice_number as string,
          invoice_date: values.invoice_date as string,
          po_number: values.po_number as string || '',
          received_date: values.received_date as string || '',
          deliver_by_date: values.deliver_by_date as string || '',
          order_number: values.order_number as string,
        },
        items,
        tax_rate: withGst ? (values.tax_rate as number || 0) : 0,
        with_gst: withGst,
        notes: values.notes as string || '',
    };
  };

  const handlePreview = async (values: Record<string, unknown>) => {
    setGenerating(true);
    try {
      openPdf(issued
        ? await billingApi.downloadInvoicePdf(Number(id))
        : await billingApi.previewPdf(buildPayload(values)));
    } catch {
      message.error('Failed to generate PDF');
    } finally {
      setGenerating(false);
    }
  };

  const handleIssue = async () => {
    let values: Record<string, unknown>;
    try {
      values = await form.validateFields();
    } catch {
      return;
    }
    setIssuing(true);
    try {
      const invoice = await billingApi.issue(Number(id), buildPayload(values));
      message.success(`Invoice ${invoice.invoice_number} issued`);
      queryClient.invalidateQueries({ queryKey: ['billing-invoices'] });
      setReloadKey((k) => k + 1);
    } catch (e) {
      message.error(errorDetail(e, 'Failed to issue invoice'));
    } finally {
      setIssuing(false);
    }
  };

  // Calculate live totals
  const items: InvoiceItem[] = Form.useWatch('items', form) || [];
  const watchedTaxRate: number = Form.useWatch('tax_rate', form) || 0;
  const taxRate = withGst ? watchedTaxRate : 0;
  const subtotal = items.reduce((s, it) => s + lineAmount(it), 0);
  const taxAmt = Math.round(subtotal * taxRate) / 100;
  const grandTotal = subtotal + taxAmt;

  if (loading) {
    return (
      <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', height: '60vh' }}>
        <Spin size="large" />
      </div>
    );
  }

  return (
    <div>
      <Space style={{ marginBottom: 16 }}>
        <Button icon={<ArrowLeftOutlined />} onClick={() => navigate('/billing')}>Back</Button>
        <Typography.Title level={4} style={{ margin: 0 }}>
          {issued ? `Invoice ${issued.invoice_number}` : 'Edit Invoice'}
        </Typography.Title>
        {issued && <Tag color="green">Issued</Tag>}
      </Space>

      {issued ? (
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 16 }}
          message={`Issued on ${issued.invoice_date.split('-').reverse().join('/')}. An issued invoice cannot be edited.`}
          description="Changes to the order do not affect it. To correct it, an admin cancels it on the Billing page and a new invoice is issued."
        />
      ) : (
        <Alert
          type="warning"
          showIcon
          style={{ marginBottom: 16 }}
          message="Not issued yet"
          description="Previews are marked Proforma. Issuing gives the invoice its number and freezes it as shown here."
        />
      )}

      <Form form={form} layout="vertical" onFinish={handlePreview} onFinishFailed={notifyMissingFields()} disabled={!!issued}>
        {/* Invoice Meta */}
        <Card title="Invoice Details" style={{ marginBottom: 16 }} size="small">
          <Row gutter={16} style={{ marginBottom: 12 }}>
            <Col xs={24}>
              <Typography.Text strong style={{ marginRight: 12 }}>Billing</Typography.Text>
              {offerBoth ? (
                <Radio.Group
                  disabled={!!issued}
                  value={withGst ? 'with_gst' : 'without_gst'}
                  onChange={(e) => setRequestedGst(e.target.value === 'with_gst')}
                  options={[
                    { value: 'with_gst', label: 'With GST' },
                    { value: 'without_gst', label: 'Without GST' },
                  ]}
                  optionType="button"
                />
              ) : (
                <Tag color={withGst ? 'blue' : 'default'}>{withGst ? 'With GST' : 'Without GST'}</Tag>
              )}
              <Typography.Text type="secondary" style={{ marginLeft: 12, fontSize: 12 }}>
                {withGst ? 'GST details and bank details are printed on the bill.' : 'No GST and no bank details on the bill.'}
              </Typography.Text>
            </Col>
          </Row>
          <Row gutter={16}>
            <Col xs={24} sm={8}>
              <Form.Item name="invoice_number" label="Invoice Number">
                <Input disabled placeholder="Assigned when issued" />
              </Form.Item>
            </Col>
            <Col xs={24} sm={8}>
              <Form.Item name="invoice_date" label="Invoice Date" rules={[{ required: true }]}>
                <Input placeholder="DD/MM/YYYY" />
              </Form.Item>
            </Col>
            <Col xs={24} sm={8}>
              <Form.Item name="po_number" label="PO Number">
                <Input />
              </Form.Item>
            </Col>
            <Col xs={24} sm={8}>
              <Form.Item name="order_number" label="Order #">
                <Input />
              </Form.Item>
            </Col>
            <Col xs={24} sm={8}>
              <Form.Item name="received_date" label="Order Received">
                <Input placeholder="DD/MM/YYYY" />
              </Form.Item>
            </Col>
            <Col xs={24} sm={8}>
              <Form.Item name="deliver_by_date" label="Deliver By">
                <Input placeholder="DD/MM/YYYY" />
              </Form.Item>
            </Col>
          </Row>
        </Card>

        {/* Seller Details */}
        <Card title="Seller Details (Your Company)" style={{ marginBottom: 16 }} size="small">
          <Row gutter={16}>
            <Col xs={24} sm={12}>
              <Form.Item name="seller_name" label="Company Name" rules={[{ required: true }]}>
                <Input />
              </Form.Item>
            </Col>
            {withGst && (
              <Col xs={24} sm={12}>
                <Form.Item name="seller_gstin" label="GSTIN">
                  <Input />
                </Form.Item>
              </Col>
            )}
            <Col xs={24}>
              <Form.Item name="seller_address" label="Address">
                <Input.TextArea rows={2} />
              </Form.Item>
            </Col>
            <Col xs={24} sm={8}>
              <Form.Item name="seller_phone" label="Phone">
                <Input />
              </Form.Item>
            </Col>
            <Col xs={24} sm={8}>
              <Form.Item name="seller_email" label="Email">
                <Input />
              </Form.Item>
            </Col>
            <Col xs={12} sm={4}>
              <Form.Item name="seller_state" label="State">
                <Input />
              </Form.Item>
            </Col>
            <Col xs={12} sm={4}>
              <Form.Item name="seller_state_code" label="State Code">
                <Input />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12}>
              <Form.Item name="seller_udyam" label="UDYAM Registration">
                <Input />
              </Form.Item>
            </Col>
          </Row>
        </Card>

        {/* Buyer Details */}
        <Card title="Bill To (Customer)" style={{ marginBottom: 16 }} size="small">
          <Row gutter={16}>
            <Col xs={24} sm={12}>
              <Form.Item name="buyer_name" label="Customer Name" rules={[{ required: true }]}>
                <Input />
              </Form.Item>
            </Col>
            {withGst && (
              <Col xs={24} sm={12}>
                <Form.Item name="buyer_gstin" label="GSTIN">
                  <Input />
                </Form.Item>
              </Col>
            )}
            <Col xs={24}>
              <Form.Item name="buyer_address" label="Address">
                <Input.TextArea rows={2} />
              </Form.Item>
            </Col>
            <Col xs={24} sm={8}>
              <Form.Item name="buyer_phone" label="Phone">
                <Input />
              </Form.Item>
            </Col>
            <Col xs={24} sm={8}>
              <Form.Item name="buyer_email" label="Email">
                <Input />
              </Form.Item>
            </Col>
            <Col xs={12} sm={4}>
              <Form.Item name="buyer_state" label="State">
                <Input />
              </Form.Item>
            </Col>
            <Col xs={12} sm={4}>
              <Form.Item name="buyer_state_code" label="State Code">
                <Input />
              </Form.Item>
            </Col>
          </Row>
        </Card>

        {/* Line Items */}
        <Card title="Line Items" style={{ marginBottom: 16 }} size="small">
          <Row gutter={8} style={{ marginBottom: 6, fontWeight: 600, fontSize: 12, color: '#555' }}>
            <Col flex="auto">Description of Goods</Col>
            {withGst && <Col style={{ width: 90 }}>HSN/SAC</Col>}
            <Col style={{ width: 90 }}>Quantity</Col>
            <Col style={{ width: 120 }}>Rate (Rs.)</Col>
            <Col style={{ width: 32 }}></Col>
          </Row>
          <Form.List name="items">
            {(fields, { add, remove }) => (
              <>
                {fields.map(({ key, name, ...rest }) => (
                  <Row key={key} gutter={8} align="middle" style={{ marginBottom: 8 }}>
                    <Col flex="auto">
                      <Form.Item {...rest} name={[name, 'description']} rules={[{ required: true, message: 'Required' }]} style={{ marginBottom: 0 }}>
                        <Input.TextArea placeholder="Description (one detail per line)" autoSize={{ minRows: 1, maxRows: 6 }} />
                      </Form.Item>
                    </Col>
                    {withGst && (
                      <Col style={{ width: 90 }}>
                        <Form.Item {...rest} name={[name, 'hsn']} style={{ marginBottom: 0 }}>
                          <Input placeholder="HSN" />
                        </Form.Item>
                      </Col>
                    )}
                    <Col style={{ width: 90 }}>
                      <Form.Item {...rest} name={[name, 'qty']} rules={[{ required: true, message: 'Qty' }]} style={{ marginBottom: 0 }}>
                        <InputNumber min={0.01} placeholder="Qty" style={{ width: '100%' }} />
                      </Form.Item>
                    </Col>
                    <Col style={{ width: 120 }}>
                      <Form.Item {...rest} name={[name, 'rate']} rules={[{ required: true, message: 'Rate' }]} style={{ marginBottom: 0 }}>
                        <InputNumber min={0} step={0.01} placeholder="Rate" style={{ width: '100%' }} prefix="Rs." />
                      </Form.Item>
                    </Col>
                    <Col>
                      {fields.length > 1 && (
                        <Button type="text" danger icon={<DeleteOutlined />} onClick={() => remove(name)} />
                      )}
                    </Col>
                  </Row>
                ))}
                <Button type="dashed" block icon={<PlusOutlined />} onClick={() => add({ description: '', hsn: '4901', qty: 1, rate: 0 })}>
                  Add Item
                </Button>
              </>
            )}
          </Form.List>

          <Divider style={{ margin: '12px 0' }} />
          <Row gutter={16}>
            <Col xs={24} sm={8}>
              {withGst && (
                <Form.Item name="tax_rate" label="GST Rate (%)">
                  <InputNumber min={0} max={100} step={0.5} style={{ width: '100%' }} />
                </Form.Item>
              )}
            </Col>
            <Col xs={24} sm={16}>
              <div style={{ textAlign: 'right', paddingTop: 30 }}>
                <Typography.Text>Subtotal: <strong>Rs.{subtotal.toLocaleString('en-IN', { minimumFractionDigits: 2 })}</strong></Typography.Text>
                <br />
                {withGst && (
                  <>
                    <Typography.Text>GST: <strong>Rs.{taxAmt.toLocaleString('en-IN', { minimumFractionDigits: 2 })}</strong></Typography.Text>
                    <br />
                  </>
                )}
                <Typography.Title level={5} style={{ margin: '4px 0 0' }}>
                  Grand Total: Rs.{grandTotal.toLocaleString('en-IN', { minimumFractionDigits: 2 })}
                </Typography.Title>
              </div>
            </Col>
          </Row>
        </Card>

        {/* Notes */}
        <Card style={{ marginBottom: 16 }} size="small">
          <Form.Item name="notes" label="Notes (optional)">
            <Input.TextArea rows={2} placeholder="Additional notes..." />
          </Form.Item>
        </Card>

      </Form>
      <Space>
        <Button
          type={issued ? 'primary' : 'default'}
          icon={<FilePdfOutlined />}
          loading={generating}
          size="large"
          onClick={() => (issued ? handlePreview({}) : form.submit())}
        >
          {issued ? 'Download PDF' : 'Preview PDF'}
        </Button>
        {!issued && canIssue && (
          <Popconfirm
            title="Issue this invoice?"
            description="It gets the next invoice number and can no longer be edited."
            okText="Issue"
            onConfirm={handleIssue}
          >
            <Button type="primary" icon={<CheckCircleOutlined />} loading={issuing} size="large">
              Issue invoice
            </Button>
          </Popconfirm>
        )}
        <Button size="large" onClick={() => navigate('/billing')}>Back to Billing</Button>
      </Space>
    </div>
  );
}
