import { useEffect, useMemo, useRef, useState } from 'react';
import { Alert, Card, Checkbox, Form, Input, InputNumber, Button, Typography, Row, Col, Select, DatePicker, message, Spin, Drawer, Space, Grid, Table, Divider, Tag, Radio } from 'antd';
import { NodeIndexOutlined, DeleteOutlined, PlusOutlined, FileTextOutlined, SwapRightOutlined } from '@ant-design/icons';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { ordersApi, type OrderCreatePayload } from '../../api/orders';
import { handleEditConflict, pickBase } from '../../api/editConflict';
import { useAuth } from '../../context/AuthContext';
import type { BillingOption, Customer, Order } from '../../types';
import { customersApi } from '../../api/customers';
import { suppliersApi } from '../../api/suppliers';
import { jobsApi } from '../../api/jobs';
import { inventoryApi } from '../../api/inventory';
import { googleFormsApi, type FormLookup, type FormSubmission } from '../../api/googleForms';
import { SURFACE_FINISHING_OPTIONS } from '../../constants/surfaceFinishing';
import { NONE_LABEL, NONE_VALUE, hasPrinting, normalizeFinishes, orderChoiceFields, productFlow, surfaceFinishValues } from '../../constants/productionSections';
import OrderAttachments from './OrderAttachments';
import OrderPipeline from '../../components/OrderPipeline';
import DropdownAutoComplete from '../../components/DropdownAutoComplete';
import DropdownCheckboxGroup from '../../components/DropdownCheckboxGroup';
import dayjs from 'dayjs';
import { notifyMissingFields } from '../../utils/formValidation';

const DEFAULT_GST_RATE = 18;
// A new order is received today and is due this many days later, unless changed.
const DEFAULT_DELIVERY_DAYS = 10;
const BILLING_CHOICES: { value: BillingOption; label: string }[] = [
  { value: 'with_gst', label: 'With GST' },
  { value: 'without_gst', label: 'Without GST' },
];

const { useBreakpoint } = Grid;

// Field names as shown on screen, for the "please fill in" message.
const FIELD_LABELS: Record<string, string> = {
  customer_id: 'Customer / Company',
  supplier_id: 'Supplier',
  order_date: 'Date',
  job_name: 'Job Name',
  qty: 'Order QTY',
  printing: 'Printing',
  surface_finishing: 'Surface and Finishing',
  punching: 'Punching',
  pasting: 'Pasting',
  slitting: 'Slitting',
  billing_options: 'Billing',
  gst_rate: 'GST %',
};

type PurchaseLine = {
  key: string;
  material_id?: number;
  description?: string;
  quantity?: number;
  unit_price?: number;
};

const toPurchaseLines = (order: Order): PurchaseLine[] =>
  (order.items || []).filter((it) => it.material_id).map((it, idx) => ({
    key: `existing-${it.id ?? idx}`,
    material_id: it.material_id ?? undefined,
    description: it.description ?? undefined,
    quantity: Number(it.quantity),
    unit_price: Number(it.unit_price),
  }));

function buildOrderPayload(values: any, purchaseLines: PurchaseLine[], enquiry = false): OrderCreatePayload {
  const isPurchase = values.order_type === 'purchase';
  const choices = orderChoiceFields(values.job_description);
  const items = isPurchase
    ? purchaseLines.map((l) => ({
        material_id: l.material_id!,
        description: l.description?.trim() || null,
        quantity: Number(l.quantity),
        unit_price: Number(l.unit_price),
      }))
    : [];
  return {
    order_type: values.order_type,
    ...(enquiry && !isPurchase ? { enquiry: true } : {}),
    customer_id: !isPurchase ? values.customer_id : null,
    supplier_id: isPurchase ? values.supplier_id : null,
    order_date: values.order_date.toISOString(),
    po_number: values.po_number || null,
    job_name: !isPurchase ? (values.job_name?.trim() || null) : null,
    job_description: !isPurchase ? (values.job_description || null) : null,
    job_size: !isPurchase ? (values.job_size || null) : null,
    printing: !isPurchase ? (values.printing || null) : null,
    printing_front: !isPurchase && hasPrinting(values.printing) ? (values.printing_front ?? null) : null,
    printing_back: !isPurchase && hasPrinting(values.printing) ? (values.printing_back ?? null) : null,
    // Choices for stages not on this job's route (e.g. Pasting on a blister card) are not saved.
    surface_finishing: !isPurchase && choices.includes('surface_finishing') ? (values.surface_finishing || []) : [],
    punching: !isPurchase && choices.includes('punching') ? (values.punching || []) : [],
    pasting: !isPurchase && choices.includes('pasting') ? (values.pasting || []) : [],
    slitting: !isPurchase && choices.includes('slitting') ? (values.slitting || []) : [],
    hsl_coating: !isPurchase && choices.includes('hsl_coating') ? (values.hsl_coating || []) : [],
    paper_type: !isPurchase ? (values.paper_type || null) : null,
    gsm: !isPurchase ? (values.gsm || null) : null,
    ups: !isPurchase ? (values.ups || null) : null,
    qty: !isPurchase ? (values.qty || null) : null,
    sheet_quantity: !isPurchase ? (values.sheet_quantity || null) : null,
    rate: !isPurchase ? (values.rate || null) : null,
    billing_options: values.billing_options || [],
    tax_rate: (values.billing_options || []).includes('with_gst') ? Number(values.gst_rate) : 0,
    received_date: values.received_date ? values.received_date.toISOString() : null,
    deliver_by_date: values.deliver_by_date ? values.deliver_by_date.toISOString() : null,
    notes: values.notes,
    items,
  };
}

export default function OrderForm() {
  const { id } = useParams();
  const isEdit = Boolean(id);
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const typeParam = searchParams.get('type');
  // ?type=enquiry is the Enquiries side of Sales: same form, saved as an enquiry.
  const isEnquiryParam = typeParam === 'enquiry';
  const [form] = Form.useForm();
  const queryClient = useQueryClient();
  const { can } = useAuth();
  // Anyone with Orders: view can open an order; changing it needs Orders: manage.
  const canManage = can('orders.manage');
  const showMoney = can('financials.view');
  // Prices, tax and billing are set by people who may edit financials; others leave them untouched.
  const canPrice = can('financials.manage');
  const [pipelineOpen, setPipelineOpen] = useState(false);
  // What a save would have sent right after the order loaded.
  const loadedPayload = useRef<Record<string, unknown> | null>(null);

  // Google Form lookup (new sales orders only)
  const [searchText, setSearchText] = useState('');
  const [formLookup, setFormLookup] = useState<FormLookup | null>(null);
  const [formLookupLoading, setFormLookupLoading] = useState(false);
  const [selectedRow, setSelectedRow] = useState<number | null>(null);
  const selectedSubmission: FormSubmission | null =
    formLookup?.submissions.find((s) => s.row === selectedRow) ?? null;
  const selectedArtworkIds = selectedSubmission ? selectedSubmission.artwork.map((a) => a.file_id) : [];

  const screens = useBreakpoint();
  const isMobile = !screens.md;

  const { data: order, isLoading: orderLoading } = useQuery({
    queryKey: ['order', id],
    queryFn: () => ordersApi.get(Number(id)),
    enabled: isEdit,
  });

  const { data: customers } = useQuery({ queryKey: ['customers-all'], queryFn: () => customersApi.list({ page_size: 1000 }), enabled: can('customers.view') });

  // One picker entry per customer: label = "Customer name / Company name",
  // value = customer id. Because the value is the id, two customers (or two
  // companies) with the same name are still distinct. If two entries would
  // look identical, the city (or phone) is appended so the admin can tell
  // them apart.
  const customerOptions = useMemo(() => {
    const items = customers?.items || [];
    const base = (c: Customer) =>
      c.company_name && c.company_name.trim() ? `${c.name} / ${c.company_name.trim()}` : c.name;
    const seen = new Map<string, number>();
    items.forEach((c) => seen.set(base(c).toLowerCase(), (seen.get(base(c).toLowerCase()) || 0) + 1));
    return items.map((c) => {
      const label = base(c);
      const extra = c.city || c.phone;
      const dup = (seen.get(label.toLowerCase()) || 0) > 1;
      return { label: dup ? `${label} (${extra || `#${c.id}`})` : label, value: c.id };
    });
  }, [customers]);
  const { data: suppliers } = useQuery({ queryKey: ['suppliers-all'], queryFn: () => suppliersApi.list({ page_size: 100 }), enabled: can('suppliers.view') });
  const { data: materialsData } = useQuery({
    queryKey: ['materials-all-for-orders'],
    queryFn: () => inventoryApi.list(),
    enabled: can('inventory.view'),
  });
  const materials = materialsData || [];
  const watchedSupplierId: number | undefined = Form.useWatch('supplier_id', form);
  const selectedSupplier = (suppliers?.items || []).find((s) => s.id === watchedSupplierId);
  // A purchase order can only include inventory items the chosen supplier supplies.
  const supplierMaterialIds = useMemo(
    () => new Set((selectedSupplier?.materials || []).map((m) => m.id)),
    [selectedSupplier],
  );
  const supplierMaterials = materials.filter((m: any) => supplierMaterialIds.has(m.id));

  const [purchaseLines, setPurchaseLines] = useState<PurchaseLine[]>([]);

  // Job Card & Production live on the exact same `orders` row once initialized.
  const { data: linkedJob } = useQuery({
    queryKey: ['order-linked-job', id, order?.print_job_id],
    queryFn: () => jobsApi.get(Number(id)),
    enabled: isEdit && !!id && !!order?.print_job_id && can('jobs.view_all'),
    refetchOnWindowFocus: true,
    refetchInterval: 15000,
    staleTime: 0,
  });

  const watchedType: 'sale' | 'purchase' | undefined = Form.useWatch('order_type', form);
  const orderType = watchedType || 'sale';
  // An enquiry is a sales order that has not been taken forward yet.
  const isEnquiry = orderType === 'sale' && (isEdit ? order?.status === 'enquiry' : isEnquiryParam);
  const listType = isEnquiry ? 'enquiry' : orderType;
  const noun = isEnquiry ? 'Enquiry' : 'Order';

  // The sidebar tells Sales Orders and Purchase Orders apart by ?type=, so keep
  // it in step with the form. Covers every way in (notification links, the
  // dashboard, switching Type on a new order), not just the order list.
  useEffect(() => {
    if (!watchedType || (isEdit && !order)) return;
    const wanted = watchedType === 'sale' && (isEnquiryParam || order?.status === 'enquiry') ? 'enquiry' : watchedType;
    if (typeParam !== wanted) {
      setSearchParams((p) => { p.set('type', wanted); return p; }, { replace: true });
    }
  }, [watchedType, typeParam, isEnquiryParam, isEdit, order, setSearchParams]);
  const qty = Form.useWatch('qty', form) || 0;
  const jobDescription = Form.useWatch('job_description', form);
  const billingOptions: BillingOption[] = Form.useWatch('billing_options', form) || [];
  // Only the choices for stages on this job description's route are asked for.
  const choices = orderChoiceFields(jobDescription);
  const finishValues = surfaceFinishValues(jobDescription);
  const surfaceOptions = SURFACE_FINISHING_OPTIONS.filter((o) => !finishValues || finishValues.includes(o.value));
  // HSL Coating is for blister cards; other jobs only show it if it already has a value.
  const showHslCoating = productFlow(jobDescription) ? choices.includes('hsl_coating') : !!order?.hsl_coating?.length;
  const ups = Form.useWatch('ups', form) || 0;
  const printingChoice: string | undefined = Form.useWatch('printing', form);
  const printsSides = hasPrinting(printingChoice);
  const rate = Form.useWatch('rate', form) || 0;

  // Auto-calculate sheet quantity and total
  const sheetQuantity = ups > 0 ? Math.ceil(qty / ups) : 0;
  const total = rate * qty;

  useEffect(() => {
    form.setFieldValue('sheet_quantity', sheetQuantity);
  }, [sheetQuantity, form]);

  // Front / Back only make sense when something is being printed.
  useEffect(() => {
    if (!printsSides) form.setFieldsValue({ printing_front: undefined, printing_back: undefined });
  }, [printsSides, form]);

  useEffect(() => {
    if (order) {
      form.setFieldsValue({
        order_type: order.order_type,
        customer_id: order.customer_id,
        supplier_id: order.supplier_id,
        order_date: dayjs(order.order_date),
        po_number: order.po_number,
        job_name: order.job_name,
        job_description: order.job_description,
        job_size: order.job_size,
        printing: order.printing,
        printing_front: order.printing_front,
        printing_back: order.printing_back,
        surface_finishing: order.surface_finishing || [],
        punching: order.punching || [],
        pasting: order.pasting || [],
        slitting: order.slitting || [],
        hsl_coating: order.hsl_coating || [],
        billing_options: order.billing_options || [],
        gst_rate: Number(order.tax_rate) > 0 ? Number(order.tax_rate) : DEFAULT_GST_RATE,
        paper_type: order.paper_type,
        gsm: order.gsm,
        ups: order.ups,
        qty: order.qty,
        sheet_quantity: order.sheet_quantity,
        rate: order.rate,
        received_date: order.received_date ? dayjs(order.received_date) : null,
        deliver_by_date: order.deliver_by_date ? dayjs(order.deliver_by_date) : null,
        notes: order.notes,
      });
      receivedBefore.current = order.received_date ? dayjs(order.received_date) : null;
      const lines = order.order_type === 'purchase' ? toPurchaseLines(order) : [];
      if (order.order_type === 'purchase') setPurchaseLines(lines);
      loadedPayload.current = buildOrderPayload(form.getFieldsValue(true), lines) as unknown as Record<string, unknown>;
    }
  }, [order, form]);

  // Lines from before Products were removed. They stay on the order record but
  // can't be edited, and saving a draft replaces them with the lines below.
  const legacyProductLines =
    order?.order_type === 'purchase' ? (order.items || []).filter((it) => !it.material_id) : [];

  const purchaseSubtotal = purchaseLines.reduce(
    (acc, l) => acc + (Number(l.quantity || 0) * Number(l.unit_price || 0)),
    0,
  );

  // Drop lines whose material the newly chosen supplier doesn't supply.
  useEffect(() => {
    if (orderType !== 'purchase' || !selectedSupplier) return;
    setPurchaseLines((prev) => {
      const kept = prev.filter((l) => !l.material_id || supplierMaterialIds.has(l.material_id));
      if (kept.length !== prev.length) {
        message.info(`Removed ${prev.length - kept.length} item(s) not supplied by ${selectedSupplier.name}`);
      }
      return kept.length === prev.length ? prev : kept;
    });
  }, [orderType, selectedSupplier, supplierMaterialIds]);

  const watchedGstRate = Number(Form.useWatch('gst_rate', form) || 0);
  const purchaseGst = billingOptions.includes('with_gst') ? watchedGstRate : 0;

  const addPurchaseLine = () => {
    setPurchaseLines((prev) => [
      ...prev,
      { key: `new-${Date.now()}-${Math.random()}` },
    ]);
  };
  const updatePurchaseLine = (key: string, patch: Partial<PurchaseLine>) => {
    setPurchaseLines((prev) => prev.map((l) => (l.key === key ? { ...l, ...patch } : l)));
  };
  const removePurchaseLine = (key: string) => {
    setPurchaseLines((prev) => prev.filter((l) => l.key !== key));
  };

  // What the Google Form last put into each field. A field still holding that
  // (or empty) can be refilled from another submission; one the user has typed
  // over is left alone, so a lookup never replaces a quantity they entered.
  const filledFromForm = useRef<Record<string, unknown>>({});
  // The received date as last set, to tell whether the delivery date still follows it.
  const receivedBefore = useRef<dayjs.Dayjs | null>(dayjs());

  const applySubmission = (s: FormSubmission) => {
    setSelectedRow(s.row);
    const incoming: Record<string, [string, unknown]> = {
      job_name: ['Job Name', s.job_name],
      job_size: ['Job Size', s.job_size],
      qty: ['Order QTY', s.qty],
      gsm: ['Paper GSM', s.gsm],
    };
    const patch: Record<string, unknown> = {};
    const kept: string[] = [];
    for (const [field, [label, value]] of Object.entries(incoming)) {
      if (value === null || value === undefined || value === '') continue;
      const current = form.getFieldValue(field);
      const blank = current === null || current === undefined || current === '';
      if (blank || current === filledFromForm.current[field]) {
        patch[field] = value;
        filledFromForm.current[field] = value;
      } else if (current !== value) {
        kept.push(label);
      }
    }
    if (s.customer_id) patch.customer_id = s.customer_id;
    form.setFieldsValue(patch);
    if (kept.length > 0) {
      message.info(`Kept the ${kept.join(', ')} you already entered. Clear a field to fill it from the form.`);
    }
  };

  const lookupForm = async () => {
    if (orderType !== 'sale') {
      message.warning('Google Form lookup is only available for sales orders');
      return;
    }
    const text = searchText.trim();
    if (text.length < 2) {
      message.warning('Enter a phone number, customer name or company name');
      return;
    }
    setFormLookupLoading(true);
    try {
      const result = await googleFormsApi.lookup(text);
      setFormLookup(result);
      setSelectedRow(null);
      if (result.customer) {
        form.setFieldValue('customer_id', result.customer.id);
      }
      if (result.submissions.length > 0) {
        applySubmission(result.submissions[0]);
        message.success(
          result.submissions.length === 1
            ? 'Filled from the Google Form submission'
            : `Found ${result.submissions.length} submissions. Filled from the latest.`,
        );
      } else {
        message.info('No Google Form submission found for this search');
      }
    } catch (e: any) {
      setFormLookup(null);
      message.error(e.response?.data?.detail || 'Google Form lookup failed');
    } finally {
      setFormLookupLoading(false);
    }
  };

  const saveMut = useMutation({
    mutationFn: ({ payload }: { payload: OrderCreatePayload; artworkIds: string[] }) =>
      isEdit
        ? ordersApi.update(Number(id), payload, pickBase(loadedPayload.current, payload))
        : ordersApi.create(payload),
    onSuccess: async (saved: Order, vars) => {
      const what = saved.status === 'enquiry' ? 'Enquiry' : 'Order';
      message.success(isEdit ? `${what} #${saved.order_number} updated` : `${what} #${saved.order_number} created`);
      if (!isEdit && vars.artworkIds.length > 0) {
        try {
          const files = await googleFormsApi.importArtwork(saved.id, vars.artworkIds);
          message.success(`Attached ${files.length} artwork file(s) from the Google Form`);
        } catch (e: any) {
          message.warning(
            `Order saved, but the artwork could not be attached: ${e.response?.data?.detail || 'unknown error'}. Upload it from the order page.`,
          );
        }
      }
      queryClient.invalidateQueries({ queryKey: ['orders'] });
      queryClient.invalidateQueries({ queryKey: ['order'] });
      queryClient.invalidateQueries({ queryKey: ['orders-for-job'] });
      queryClient.invalidateQueries({ queryKey: ['order-for-job'] });
      queryClient.invalidateQueries({ queryKey: ['jobs'] });
      queryClient.invalidateQueries({ queryKey: ['job'] });
      queryClient.invalidateQueries({ queryKey: ['order-linked-job'] });
      // Back to the list, so it is clear the change was saved.
      navigate(`/orders?type=${saved.status === 'enquiry' ? 'enquiry' : saved.order_type}`);
    },
    onError: (e: any) => {
      if (handleEditConflict(e, () => queryClient.invalidateQueries({ queryKey: ['order', id] }))) return;
      message.error(e.response?.data?.detail || 'Failed to save');
    },
  });

  // Moving the received date moves the delivery date with it, as long as the
  // delivery date is still the one worked out from the received date.
  const convertMut = useMutation({
    mutationFn: ordersApi.convert,
    onSuccess: (converted: Order) => {
      message.success(`Enquiry #${converted.order_number} is now a draft order. Confirm it from the Sales Orders list.`);
      queryClient.invalidateQueries({ queryKey: ['orders'] });
      queryClient.invalidateQueries({ queryKey: ['order'] });
      navigate('/orders?type=sale');
    },
    onError: (e: any) => message.error(e.response?.data?.detail || 'Failed to convert the enquiry'),
  });

  const onValuesChange = (changed: Record<string, any>, all: Record<string, any>) => {
    if (!('received_date' in changed) || !changed.received_date) return;
    const previous = receivedBefore.current;
    receivedBefore.current = changed.received_date;
    const due = all.deliver_by_date;
    if (!due || (previous && dayjs(due).isSame(dayjs(previous).add(DEFAULT_DELIVERY_DAYS, 'day'), 'day'))) {
      form.setFieldValue('deliver_by_date', dayjs(changed.received_date).add(DEFAULT_DELIVERY_DAYS, 'day'));
    }
  };

  const onFinish = (values: any) => {
    const isPurchase = values.order_type === 'purchase';

    if (!isPurchase) {
      // The form rules already block this; keep a guard so a missed choice is never saved.
      const missing = [
        !String(values.printing || '').trim() && 'Printing',
        choices.includes('surface_finishing') && !(values.surface_finishing || []).length && 'Surface and Finishing',
        choices.includes('punching') && !(values.punching || []).length && 'Punching',
        choices.includes('pasting') && !(values.pasting || []).length && 'Pasting',
        choices.includes('slitting') && !(values.slitting || []).length && 'Slitting',
      ].filter(Boolean);
      if (missing.length > 0) {
        message.error(`Select an option, or "${NONE_LABEL}", for: ${missing.join(', ')}`);
        return;
      }
    }

    if (canPrice && !(values.billing_options || []).length) {
      message.error('Select a Billing option: With GST or Without GST');
      return;
    }
    if (canPrice && (values.billing_options || []).includes('with_gst') && !(Number(values.gst_rate) > 0)) {
      message.error('Enter the GST percentage for With GST billing');
      return;
    }

    if (isPurchase) {
      if (purchaseLines.length === 0) {
        message.error('Add at least one line item to a Purchase Order');
        return;
      }
      for (const l of purchaseLines) {
        if (!l.material_id) {
          message.error('Pick an inventory item for each line');
          return;
        }
        if (!l.quantity || l.quantity <= 0) {
          message.error('Enter quantity > 0 for each line');
          return;
        }
        if (canPrice && (l.unit_price == null || l.unit_price < 0)) {
          message.error('Enter rate for each line');
          return;
        }
      }
    }

    saveMut.mutate({
      artworkIds: isEdit ? [] : selectedArtworkIds,
      payload: buildOrderPayload(values, purchaseLines, !isEdit && isEnquiry),
    });
  };

  if (isEdit && orderLoading) return <Spin style={{ display: 'block', margin: '100px auto' }} />;

  return (
    <div>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 12, flexWrap: 'wrap', gap: 8 }}>
        <Typography.Title level={4} style={{ margin: 0 }}>{isEdit ? `${noun} Details` : `New ${noun}`}</Typography.Title>
        {isEdit && order && (
          <Space wrap>
            {order.print_job_id && can('jobs.view_all') && (
              <Button icon={<FileTextOutlined />} onClick={() => navigate(`/jobs/${order.id}/edit`)}>
                Job Card #{order.print_job_number}
              </Button>
            )}
            {order.order_type === 'sale' && order.status === 'confirmed' && !order.print_job_id && can('jobs.manage') && (
              <Button type="primary" ghost icon={<PlusOutlined />} onClick={() => navigate(`/jobs/new?order_id=${order.id}`)}>
                Create Job Card
              </Button>
            )}
            {order.status === 'enquiry' && canManage && (
              <Button type="primary" icon={<SwapRightOutlined />} loading={convertMut.isPending} onClick={() => convertMut.mutate(order.id)}>
                Convert to Order
              </Button>
            )}
            <Button icon={<NodeIndexOutlined />} onClick={() => setPipelineOpen(true)}>
              View Order Pipeline
            </Button>
          </Space>
        )}
      </div>

      {!isEdit && (
        <Typography.Paragraph type="secondary" style={{ marginBottom: 12 }}>
          Tip: After saving, open the {noun.toLowerCase()} from the list to upload PDFs / images and view the production pipeline.
        </Typography.Paragraph>
      )}

      {!isEdit && orderType === 'sale' && (
        <Card size="small" title="Fill from Google Form" style={{ marginBottom: 12 }}>
          <Space direction="vertical" style={{ width: '100%' }} size="small">
            <Input.Search
              placeholder="Phone number, customer name or company name"
              value={searchText}
              onChange={(e) => setSearchText(e.target.value)}
              onSearch={lookupForm}
              loading={formLookupLoading}
              enterButton="Find order form"
              allowClear
              style={{ maxWidth: 520 }}
            />
            {formLookup && formLookup.submissions.length > 1 && (
              <Select
                style={{ maxWidth: 520 }}
                value={selectedRow ?? undefined}
                onChange={(row: number) => {
                  const s = formLookup.submissions.find((x) => x.row === row);
                  if (s) applySubmission(s);
                }}
                options={formLookup.submissions.map((s) => ({
                  value: s.row,
                  label: `${s.submitted_at ? dayjs(s.submitted_at).format('DD MMM YYYY HH:mm') : 'Submission'} - ${s.job_name ?? 'no job name'}${s.company || s.name ? ` (${[s.name, s.company].filter(Boolean).join(' / ')})` : ''}`,
                }))}
              />
            )}
            {formLookup && formLookup.customer && (
              <Alert type="success" showIcon message={`Customer matched: ${formLookup.customer.name}${formLookup.customer.company_name ? ` / ${formLookup.customer.company_name}` : ''}`} />
            )}
            {formLookup && !formLookup.customer && formLookup.customers.length > 1 && (
              <Alert type="info" showIcon message={`${formLookup.customers.length} customers match. Each submission fills in its own customer; otherwise pick the customer below.`} />
            )}
            {formLookup && !formLookup.customer && formLookup.customers.length <= 1 && formLookup.submissions.length > 0 && !formLookup.submissions.some((s) => s.customer_id) && (
              <Alert type="warning" showIcon message="No customer on file matches this search. Pick the customer below, or add them first." />
            )}
            {selectedSubmission && (
              <Space wrap size="small">
                <Typography.Text type="secondary">Artwork from the form:</Typography.Text>
                {selectedSubmission.artwork.length === 0 && <Typography.Text type="secondary">none</Typography.Text>}
                {selectedSubmission.artwork.map((a) => (
                  <Tag key={a.file_id}>{a.name}</Tag>
                ))}
                {selectedSubmission.artwork.length > 0 && (
                  <Typography.Text type="secondary">Attached when you save the order.</Typography.Text>
                )}
              </Space>
            )}
          </Space>
        </Card>
      )}

      <Card>
        <Form form={form} layout="vertical" initialValues={{ order_type: typeParam === 'purchase' ? 'purchase' : 'sale', order_date: dayjs(), received_date: dayjs(), deliver_by_date: dayjs().add(DEFAULT_DELIVERY_DAYS, 'day'), surface_finishing: [], punching: [], pasting: [], slitting: [], hsl_coating: [], billing_options: [], gst_rate: DEFAULT_GST_RATE }} onValuesChange={onValuesChange} onFinish={onFinish} onFinishFailed={notifyMissingFields(FIELD_LABELS)} disabled={!canManage}>
          <Form.Item name="order_type" hidden>
            <Input />
          </Form.Item>
          {orderType === 'sale' && (
            <Form.Item
              name="job_description"
              label={<span style={{ fontWeight: 700, fontSize: 17.6 }}>Job Description</span>}
            >
              <DropdownAutoComplete category="job_description" placeholder="Select job description" />
            </Form.Item>
          )}
          <Row gutter={16}>
            <Col xs={24} sm={6}>
              <Form.Item name="po_number" label="PO Number">
                <Input placeholder="Purchase order number" />
              </Form.Item>
            </Col>
            <Col xs={24} sm={6}>
              {orderType === 'sale' ? (
                <Form.Item name="customer_id" label="Customer / Company" rules={[{ required: true, message: 'Select a customer' }]}>
                  <Select
                    showSearch
                    optionFilterProp="label"
                    placeholder="Select customer / company"
                    options={customerOptions}
                  />
                </Form.Item>
              ) : (
                <Form.Item name="supplier_id" label="Supplier" rules={[{ required: true }]}>
                  <Select
                    showSearch
                    optionFilterProp="label"
                    placeholder="Select supplier"
                    options={(suppliers?.items || []).map((s) => ({ label: s.name, value: s.id }))}
                  />
                </Form.Item>
              )}
            </Col>
            <Col xs={24} sm={6}>
              <Form.Item name="order_date" label={orderType === 'purchase' ? 'Purchase Date' : 'Date'} rules={[{ required: true }]}>
                <DatePicker style={{ width: '100%' }} />
              </Form.Item>
            </Col>
          </Row>

          {orderType === 'sale' && (
            <>
              <Divider orientation="left" plain style={{ margin: '4px 0 12px' }}>
                Job details (shared across Sales Order, Job Card & Production)
              </Divider>
              <Row gutter={16}>
                <Col xs={24} sm={12}>
                  <Form.Item name="job_name" label="Job Name" rules={[{ required: true, message: 'Enter the job name', whitespace: true }]}>
                    <Input placeholder="e.g. Dr.Brite scrubber card" maxLength={255} />
                  </Form.Item>
                </Col>
                <Col xs={24} sm={6}>
                  <Form.Item name="qty" label="Order QTY" rules={[{ required: true, message: 'Enter the order quantity' }]}>
                    <InputNumber min={1} placeholder="Total qty" style={{ width: '100%' }} />
                  </Form.Item>
                </Col>
                <Col xs={24} sm={6}>
                  <Form.Item name="job_size" label="Job Size">
                    <DropdownAutoComplete category="print_size" placeholder="e.g. 7.5 x 12" />
                  </Form.Item>
                </Col>
              </Row>

              <Row gutter={16}>
                <Col xs={24} sm={6}>
                  <Form.Item name="paper_type" label="Paper Type">
                    <DropdownAutoComplete category="paper_type" placeholder="e.g. Duplex G/B" />
                  </Form.Item>
                </Col>
                <Col xs={24} sm={4}>
                  <Form.Item name="gsm" label="Paper GSM">
                    <InputNumber min={1} placeholder="GSM" style={{ width: '100%' }} />
                  </Form.Item>
                </Col>
                <Col xs={24} sm={4}>
                  <Form.Item name="ups" label="Cards per Sheet (UPS)">
                    <InputNumber min={1} max={100} placeholder="Cards/sheet" style={{ width: '100%' }} />
                  </Form.Item>
                </Col>
                <Col xs={24} sm={4}>
                  <Form.Item name="sheet_quantity" label="Sheet Quantity">
                    <InputNumber min={0} readOnly placeholder="Order QTY ÷ UPS" style={{ width: '100%' }} />
                  </Form.Item>
                </Col>
                {showMoney && (
                <Col xs={24} sm={3}>
                  <Form.Item name="rate" label="Rate">
                    <InputNumber min={0} precision={2} placeholder="Rate" style={{ width: '100%' }} prefix="₹" disabled={!canPrice || !canManage} />
                  </Form.Item>
                </Col>
                )}
                {showMoney && (
                <Col xs={24} sm={3}>
                  <Form.Item label="Total">
                    <InputNumber
                      value={total}
                      readOnly
                      style={{ width: '100%', fontWeight: 'bold' }}
                      prefix="₹"
                      formatter={(v) => `${Number(v || 0).toLocaleString('en-IN')}`}
                    />
                  </Form.Item>
                </Col>
                )}
              </Row>

              <Row gutter={16}>
                <Col xs={24} sm={8}>
                  <Form.Item
                    name="printing"
                    label={<span style={{ fontWeight: 700, fontSize: 16 }}>Printing</span>}
                    rules={[{ required: true, whitespace: true, message: `Select a printing option, or "${NONE_LABEL}"` }]}
                    style={printsSides ? { marginBottom: 8 } : undefined}
                  >
                    <DropdownAutoComplete
                      category="printing"
                      placeholder="e.g. 4 + 1 Col"
                      extraOptions={[{ value: NONE_LABEL, label: NONE_LABEL }]}
                    />
                  </Form.Item>
                  {printsSides && (
                    <Row gutter={12}>
                      <Col span={12}>
                        <Form.Item name="printing_front" label="Front">
                          <InputNumber min={0} max={99} precision={0} placeholder="Front" style={{ width: '100%' }} />
                        </Form.Item>
                      </Col>
                      <Col span={12}>
                        <Form.Item name="printing_back" label="Back">
                          <InputNumber min={0} max={99} precision={0} placeholder="Back" style={{ width: '100%' }} />
                        </Form.Item>
                      </Col>
                    </Row>
                  )}
                </Col>
              </Row>

              {choices.includes('surface_finishing') && (
              <Form.Item
                name="surface_finishing"
                label={<span style={{ fontWeight: 700, fontSize: 16 }}>Surface and Finishing</span>}
                extra={finishValues
                  ? 'OGR (Food Grade) can be added.'
                  : 'Choose one of UV/Drip, Lamination or Aqua. OGR (Food Grade) can be added to any of them.'}
                normalize={normalizeFinishes}
                rules={[{ required: true, type: 'array', min: 1, message: `Select at least one option, or "${NONE_LABEL}"` }]}
              >
                <Checkbox.Group
                  options={[...surfaceOptions, { value: NONE_VALUE, label: NONE_LABEL }]}
                  style={{ fontSize: 15 }}
                />
              </Form.Item>
              )}
              {choices.includes('punching') && (
              <Form.Item
                name="punching"
                label={<span style={{ fontWeight: 700, fontSize: 16 }}>Punching</span>}
                rules={[{ required: true, type: 'array', min: 1, message: `Select at least one option, or "${NONE_LABEL}"` }]}
              >
                <DropdownCheckboxGroup category="punching" withNone />
              </Form.Item>
              )}
              {choices.includes('pasting') && (
              <Form.Item
                name="pasting"
                label={<span style={{ fontWeight: 700, fontSize: 16 }}>Pasting</span>}
                extra="Choose one option."
                rules={[{ required: true, type: 'array', min: 1, message: `Select one option, or "${NONE_LABEL}"` }]}
              >
                <DropdownCheckboxGroup category="pasting" withNone single />
              </Form.Item>
              )}
              {choices.includes('slitting') && (
              <Form.Item
                name="slitting"
                label={<span style={{ fontWeight: 700, fontSize: 16 }}>Slitting</span>}
                rules={[{ required: true, type: 'array', min: 1, message: `Select at least one option, or "${NONE_LABEL}"` }]}
              >
                <DropdownCheckboxGroup category="slitting" withNone />
              </Form.Item>
              )}
              <Form.Item
                name="hsl_coating"
                hidden={!showHslCoating}
                label={<span style={{ fontWeight: 700, fontSize: 16 }}>HSL Coating</span>}
              >
                <DropdownCheckboxGroup category="hsl_coating" withNone />
              </Form.Item>
            </>
          )}

          {orderType === 'purchase' && (
            <>
              <Divider style={{ margin: '8px 0 16px' }}>Items</Divider>
              {legacyProductLines.length > 0 && (
                <Alert
                  type="warning"
                  showIcon
                  style={{ marginBottom: 12 }}
                  message={`This order has ${legacyProductLines.length} old product line(s): ${legacyProductLines.map((it) => it.product_name).join(', ')}`}
                  description={
                    order?.status === 'draft'
                      ? 'Products are no longer used. Saving this order will remove these lines, so add the matching inventory items below first.'
                      : 'Products are no longer used. These lines are kept on the order for the record but are not shown in the table below.'
                  }
                />
              )}
              <Table
                rowKey="key"
                dataSource={purchaseLines}
                pagination={false}
                size="small"
                locale={{ emptyText: 'No line items. Click "Add Item" to start.' }}
                columns={[
                  {
                    title: 'Inventory Item',
                    dataIndex: 'material_id',
                    render: (_: any, row: PurchaseLine) => {
                      return (
                        <Select
                          showSearch
                          optionFilterProp="label"
                          placeholder={watchedSupplierId ? 'Select inventory item' : 'Select a supplier first'}
                          disabled={!watchedSupplierId}
                          value={row.material_id}
                          style={{ width: '100%', minWidth: 180 }}
                          options={supplierMaterials.map((m: any) => ({ label: m.name, value: m.id }))}
                          notFoundContent={watchedSupplierId ? 'This supplier has no inventory items linked. Add them on the Suppliers page.' : undefined}
                          onChange={(v) => updatePurchaseLine(row.key, { material_id: v })}
                        />
                      );
                    },
                  },
                  {
                    title: 'Description',
                    dataIndex: 'description',
                    render: (_: any, row: PurchaseLine) => (
                      <Input
                        placeholder="Description (optional)"
                        value={row.description}
                        maxLength={500}
                        style={{ minWidth: 160 }}
                        onChange={(e) => updatePurchaseLine(row.key, { description: e.target.value })}
                      />
                    ),
                  },
                  {
                    // Fixed to the material's stock unit so received qty adds straight to stock.
                    title: 'Unit',
                    width: 90,
                    render: (_: any, row: PurchaseLine) =>
                      materials.find((m: any) => m.id === row.material_id)?.unit ?? '—',
                  },
                  {
                    title: 'Qty',
                    dataIndex: 'quantity',
                    width: 110,
                    render: (_: any, row: PurchaseLine) => (
                      <InputNumber
                        min={0}
                        step={0.001}
                        precision={3}
                        value={row.quantity}
                        style={{ width: '100%' }}
                        onChange={(v) => updatePurchaseLine(row.key, { quantity: v == null ? undefined : Number(v) })}
                      />
                    ),
                  },
                  ...(showMoney ? [{
                    title: 'Rate (₹)',
                    dataIndex: 'unit_price',
                    width: 130,
                    render: (_: any, row: PurchaseLine) => (
                      <InputNumber
                        min={0}
                        step={0.01}
                        precision={2}
                        value={row.unit_price}
                        style={{ width: '100%' }}
                        disabled={!canPrice || !canManage}
                        onChange={(v) => updatePurchaseLine(row.key, { unit_price: v == null ? undefined : Number(v) })}
                      />
                    ),
                  },
                  {
                    title: 'Total',
                    width: 110,
                    align: 'right' as const,
                    render: (_: any, row: PurchaseLine) =>
                      `₹${(Number(row.quantity || 0) * Number(row.unit_price || 0)).toLocaleString('en-IN', { maximumFractionDigits: 2 })}`,
                  }] : []),
                  {
                    title: '',
                    width: 50,
                    render: (_: any, row: PurchaseLine) => (
                      <Button danger type="text" icon={<DeleteOutlined />} onClick={() => removePurchaseLine(row.key)} />
                    ),
                  },
                ]}
              />
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 12, marginBottom: 8 }}>
                <Button icon={<PlusOutlined />} onClick={addPurchaseLine} disabled={!watchedSupplierId}>Add Item</Button>
                {showMoney && (
                <div style={{ textAlign: 'right' }}>
                  <Typography.Text strong>
                    Subtotal: ₹{purchaseSubtotal.toLocaleString('en-IN', { maximumFractionDigits: 2 })}
                  </Typography.Text>
                  {purchaseGst > 0 && (
                    <>
                      <br />
                      <Typography.Text>
                        GST @ {purchaseGst}%: ₹{(purchaseSubtotal * purchaseGst / 100).toLocaleString('en-IN', { maximumFractionDigits: 2 })}
                      </Typography.Text>
                      <br />
                      <Typography.Text strong>
                        Total: ₹{(purchaseSubtotal * (1 + purchaseGst / 100)).toLocaleString('en-IN', { maximumFractionDigits: 2 })}
                      </Typography.Text>
                    </>
                  )}
                </div>
                )}
              </div>
              {showMoney && (
              <Row gutter={16} align="top">
                <Col xs={24} sm={12}>
                  <Form.Item
                    name="billing_options"
                    label={<span style={{ fontWeight: 700, fontSize: 16 }}>Billing</span>}
                    rules={canPrice ? [{ required: true, type: 'array', min: 1, message: 'Select With GST or Without GST' }] : []}
                    getValueProps={(v: BillingOption[] | undefined) => ({ value: v?.[0] })}
                    normalize={(v: BillingOption) => (v ? [v] : [])}
                  >
                    <Radio.Group options={BILLING_CHOICES} disabled={!canPrice || !canManage} />
                  </Form.Item>
                </Col>
                {billingOptions.includes('with_gst') && (
                  <Col xs={24} sm={6}>
                    <Form.Item
                      name="gst_rate"
                      label="GST %"
                      rules={[
                        { required: true, message: 'Enter the GST percentage' },
                        { type: 'number', min: 0.01, max: 100, message: 'GST % must be between 0 and 100' },
                      ]}
                    >
                      <InputNumber min={0} max={100} step={0.5} addonAfter="%" style={{ width: '100%' }} disabled={!canPrice || !canManage} />
                    </Form.Item>
                  </Col>
                )}
              </Row>
              )}
            </>
          )}

          {orderType === 'sale' && (
            <>
              {showMoney && (
              <Row gutter={16} align="top">
                <Col xs={24} sm={12}>
                  <Form.Item
                    name="billing_options"
                    label={<span style={{ fontWeight: 700, fontSize: 16 }}>Billing</span>}
                    rules={canPrice ? [{ required: true, type: 'array', min: 1, message: 'Select at least one: With GST or Without GST' }] : []}
                  >
                    <Checkbox.Group options={BILLING_CHOICES} style={{ fontSize: 15 }} disabled={!canPrice || !canManage} />
                  </Form.Item>
                </Col>
                {billingOptions.includes('with_gst') && (
                  <Col xs={24} sm={6}>
                    <Form.Item
                      name="gst_rate"
                      label="GST %"
                      rules={[
                        { required: true, message: 'Enter the GST percentage' },
                        { type: 'number', min: 0.01, max: 100, message: 'GST % must be between 0 and 100' },
                      ]}
                    >
                      <InputNumber min={0} max={100} step={0.5} addonAfter="%" style={{ width: '100%' }} disabled={!canPrice || !canManage} />
                    </Form.Item>
                  </Col>
                )}
              </Row>
              )}
              <Typography.Text strong style={{ display: 'block', marginBottom: 8, marginTop: 8 }}>Delivery Schedule</Typography.Text>
              <Row gutter={16}>
                <Col xs={24} sm={6}>
                  <Form.Item name="received_date" label="Order Received Date">
                    <DatePicker style={{ width: '100%' }} />
                  </Form.Item>
                </Col>
                <Col xs={24} sm={6}>
                  <Form.Item name="deliver_by_date" label="To Deliver By">
                    <DatePicker style={{ width: '100%' }} />
                  </Form.Item>
                </Col>
              </Row>
            </>
          )}

          <Row gutter={16}>
            <Col xs={24}>
              <Form.Item name="notes" label="Notes">
                <Input.TextArea rows={2} placeholder="Order notes..." />
              </Form.Item>
            </Col>
          </Row>

          <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
            <Button disabled={false} onClick={() => navigate(`/orders?type=${listType}`)}>{canManage ? 'Cancel' : 'Back'}</Button>
            {canManage && (
            <Button type="primary" htmlType="submit" loading={saveMut.isPending}>
              {isEdit ? `Update ${noun}` : `Create ${noun}`}
            </Button>
            )}
          </div>
        </Form>
      </Card>

      {isEdit && order && (
        <div style={{ marginTop: 16 }}>
          <OrderAttachments orderId={order.id} />
        </div>
      )}

      {isEdit && order && (
        <Drawer
          title="Order Pipeline"
          placement={isMobile ? 'bottom' : 'right'}
          width={isMobile ? '100%' : 460}
          height={isMobile ? '85vh' : undefined}
          onClose={() => setPipelineOpen(false)}
          open={pipelineOpen}
          destroyOnClose
        >
          <OrderPipeline order={order} job={linkedJob ?? null} />
        </Drawer>
      )}
    </div>
  );
}
