import { useEffect, useMemo, useRef, useState } from 'react';
import {
  Card,
  Checkbox,
  Form,
  Input,
  InputNumber,
  Button,
  Typography,
  Row,
  Col,
  DatePicker,
  Select,
  message,
  Spin,
  Tabs,
  Tag,
  Space,
  Table,
  Empty,
  Tooltip,
  Alert,
  Timeline,
  Collapse,
  Statistic,
  Grid,
  Divider,
  Result,
} from 'antd';
import {
  PlusOutlined,
  ThunderboltOutlined,
  HistoryOutlined,
  CheckCircleFilled,
  ClockCircleFilled,
  PlayCircleFilled,
  ReloadOutlined,
  ArrowLeftOutlined,
  FileTextOutlined,
} from '@ant-design/icons';
import { useNavigate, useParams, useLocation, useSearchParams } from 'react-router-dom';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { jobsApi } from '../../api/jobs';
import { handleEditConflict, pickBase } from '../../api/editConflict';
import { ordersApi } from '../../api/orders';
import { customersApi } from '../../api/customers';
import { inventoryApi } from '../../api/inventory';
import { useAuth } from '../../context/AuthContext';
import DropdownAutoComplete from '../../components/DropdownAutoComplete';
import { SURFACE_FINISHING_OPTIONS } from '../../constants/surfaceFinishing';
import { notifyMissingFields } from '../../utils/formValidation';
import {
  NONE_LABEL,
  NONE_VALUE,
  SECTION_LABELS,
  activeSections,
  hasPrinting,
  normalizeFinishes,
  withoutNone,
  coatingNeedsThinner,
  finalReadyQtyLabel,
  readyQtyLabel,
} from '../../constants/productionSections';
import { ALLOWANCE_COLORS, allowanceTone, allowanceTrail } from '../../constants/wastageAllowance';
import DropdownCheckboxGroup from '../../components/DropdownCheckboxGroup';
import dayjs from 'dayjs';
import type {
  Order,
  PrintJob,
  SectionStatus,
  ProductionSection,
  MaterialCalcSuggestion,
} from '../../types';

// The order's Sheet Quantity (order qty / UPS, rounded up). The sales order
// stores it; work it out the same way if it was left blank.
const orderSheetQuantity = (o?: Order): number | undefined => {
  if (!o) return undefined;
  if ((o.sheet_quantity ?? 0) > 0) return o.sheet_quantity as number;
  if ((o.qty ?? 0) > 0 && (o.ups ?? 0) > 0) return Math.ceil((o.qty as number) / (o.ups as number));
  return undefined;
};

interface MaterialRow {
  key: string;
  material_id: number | null;
  quantity_assigned: number;
}

const sectionStyle: React.CSSProperties = { fontWeight: 700, fontSize: 15, color: '#003580' };

// Per-section "qty" + "wastage" + "net_qty" field names in the form.
const SECTION_QTY_FIELDS: Record<
  ProductionSection,
  { qty?: string; wastage?: string; net?: string }
> = {
  printing: { qty: 'printing_qty_in', wastage: 'printing_wastage', net: 'printing_net_qty' },
  uv: { qty: 'uv_qty', wastage: 'uv_wastage', net: 'uv_net_qty' },
  lamination: { qty: 'lamination_qty', wastage: 'lamination_wastage', net: 'lamination_net_qty' },
  aqua: { qty: 'aqua_qty', wastage: 'aqua_wastage', net: 'aqua_net_qty' },
  punching: { qty: 'punching_qty', wastage: 'punching_wastage', net: 'punching_net_qty' },
  pasting: { qty: 'pasting_qty', wastage: 'pasting_wastage', net: 'pasting_net_qty' },
  slitting: { qty: 'slitting_qty', wastage: 'slitting_wastage', net: 'slitting_net_qty' },
  coating: { qty: 'coating_qty', wastage: 'coating_wastage', net: 'coating_net_qty' },
  final_cutting: {
    qty: 'final_cutting_qty_in',
    wastage: 'final_cutting_wastage',
    net: 'final_qty',
  },
  packing: { qty: 'packing_qty', wastage: undefined, net: undefined },
  transport: {},
};

// Production fields the operator types in that are quantities/amounts. They
// start at 0 instead of blank. (Stored as text in the database, so the default
// is the string '0'.) Descriptive fields — film, gum, coating type, thinner,
// transporter, tempo, address, the Yes/No UV flags — stay blank on purpose.
const ZERO_TEXT_FIELDS = [
  'ink_c',
  'ink_m',
  'ink_y',
  'ink_k',
  'packing_bundles',
  'packing_boxes',
] as const;

// Wastage fields are numeric columns.
const ZERO_NUMBER_FIELDS = [
  'printing_wastage',
  'uv_wastage',
  'lamination_wastage',
  'aqua_wastage',
  'punching_wastage',
  'pasting_wastage',
  'slitting_wastage',
  'coating_wastage',
  'final_cutting_wastage',
] as const;

const ZERO_DEFAULTS: Record<string, string | number> = {
  ...Object.fromEntries(ZERO_TEXT_FIELDS.map((f) => [f, '0'])),
  ...Object.fromEntries(ZERO_NUMBER_FIELDS.map((f) => [f, 0])),
};

const isBlank = (v: unknown) => v === null || v === undefined || v === '';

// A stage is either being worked on or finished. (A stage nobody has touched
// yet is "pending": it shows no choice until one is made.)
const STATUS_OPTIONS: { value: SectionStatus; label: string }[] = [
  { value: 'in_progress', label: 'In Progress' },
  { value: 'completed', label: 'Completed' },
];

/** Plain text for a Form.Item that only displays its value (no input box). */
function ReadOnlyText({ value }: { value?: string | null }) {
  return <Typography.Text strong style={{ display: 'block', lineHeight: '32px' }}>{value || '-'}</Typography.Text>;
}

function statusTag(status: SectionStatus | string | undefined) {
  if (status === 'completed')
    return (
      <Tag color="green" icon={<CheckCircleFilled />}>
        Completed
      </Tag>
    );
  if (status === 'in_progress')
    return (
      <Tag color="blue" icon={<PlayCircleFilled />}>
        In Progress
      </Tag>
    );
  return (
    <Tag color="default" icon={<ClockCircleFilled />}>
      Pending
    </Tag>
  );
}

export default function JobForm() {
  const { id } = useParams();
  const location = useLocation();
  const [searchParams] = useSearchParams();
  const isEdit = Boolean(id);
  // View-only mode: route ends with /view (used to preview printed/delivered/cancelled jobs).
  const isViewOnly = isEdit && location.pathname.endsWith('/view');
  const navigate = useNavigate();
  const [form] = Form.useForm();
  const queryClient = useQueryClient();
  const { user, can } = useAuth();

  // Without "manage job cards" a user updates only their own stage's section.
  const isOperator = !can('jobs.manage');
  // Operators work only on the production stage the job card is waiting on, and
  // only if it is one of their assigned stages. Information, Cutting and
  // Materials are office-managed, so they are read-only for operators.
  // Admin/super_admin/manager can edit everything on the unified row.
  const myStages = (user?.production_stages ?? []) as string[];
  const canEditInformation = !isOperator;
  const canEditCutting = !isOperator;
  // Update Logs tab restricted to admin/super_admin per client request.
  const isAdminOrSuper = can('logs.view');

  const screens = Grid.useBreakpoint();
  const isMobile = !screens.md;

  const [materialRows, setMaterialRows] = useState<MaterialRow[]>([]);
  const [activeTab, setActiveTab] = useState<string>('information');
  const [activePanels, setActivePanels] = useState<string[]>(['printing']);
  const [spVisible, setSpVisible] = useState<number>(0); // 0..4 → number of SP fields visible

  const { data: job, isLoading, isError: jobLoadFailed, error: jobLoadError } = useQuery({
    queryKey: ['job', id],
    queryFn: () => jobsApi.get(Number(id)),
    enabled: isEdit,
    staleTime: 0,
    refetchOnMount: 'always',
  });

  const { data: materials } = useQuery({
    queryKey: ['materials'],
    queryFn: inventoryApi.list,
    enabled: can('inventory.view'),
  });

  // Only confirmed sales orders can be linked to a new job card.
  const { data: ordersData } = useQuery({
    queryKey: ['orders-for-job'],
    queryFn: () =>
      ordersApi.list({ page: 1, page_size: 500, order_type: 'sale', status: 'confirmed' }),
    enabled: can('orders.view'),
    // Always read the orders afresh: Order QTY and Sheet Quantity are copied from them.
    staleTime: 0,
    refetchOnMount: 'always',
  });

  // On edit, the job's own order may no longer be 'confirmed' (e.g. completed),
  // so load it separately to keep it in the picker.
  const { data: linkedOrder } = useQuery({
    queryKey: ['order-for-job', job?.order_id],
    queryFn: () => ordersApi.get(job!.order_id as number),
    enabled: isEdit && !!job?.order_id,
  });

  const orderPool = useMemo(() => {
    const items = ordersData?.items || [];
    return linkedOrder && !items.some((o) => o.id === linkedOrder.id)
      ? [linkedOrder, ...items]
      : items;
  }, [ordersData, linkedOrder]);

  const watchedOrderId: number | undefined = Form.useWatch('order_id', form);
  const watchedJobDescription: string | undefined = Form.useWatch('job_description', form);
  const watchedQty: number | undefined = Form.useWatch('quantity', form);
  const watchedUps: number | undefined = Form.useWatch('cards_per_sheet', form);
  const watchedHsl: string[] | undefined = Form.useWatch('hsl_coating', form);
  const watchedPrinting: string | undefined = Form.useWatch('printing', form);
  const watchedPrintingFront: number | undefined = Form.useWatch('printing_front', form);
  const watchedPrintingBack: number | undefined = Form.useWatch('printing_back', form);
  const watchedSurface: string[] | undefined = Form.useWatch('surface_finishing', form);
  const watchedPunching: string[] | undefined = Form.useWatch('punching', form);
  const watchedPasting: string[] | undefined = Form.useWatch('pasting', form);
  const showHslField =
    String(watchedJobDescription || '').trim().toLowerCase() === 'blister card' ||
    (watchedHsl || []).length > 0;
  const realHslChoices = withoutNone(watchedHsl);
  // Solvent based coating takes a Thinner entry; water based shows the coating type only.
  const needsThinner = coatingNeedsThinner(watchedHsl);
  const hasAutoSheetQty = Number(watchedQty || 0) > 0 && Number(watchedUps || 0) > 0;

  // The production sections this job card goes through: UV / Lamination / Aqua
  // and Pasting only appear when the sales order asked for them.
  const activeSecs = useMemo(
    () =>
      activeSections({
        job_description: watchedJobDescription,
        surface_finishing: watchedSurface,
        pasting: watchedPasting,
        uv_status: job?.uv_status,
        lamination_status: job?.lamination_status,
        aqua_status: job?.aqua_status,
        pasting_status: job?.pasting_status,
        slitting_status: job?.slitting_status,
      }),
    [
      watchedJobDescription,
      watchedSurface,
      watchedPasting,
      job?.uv_status,
      job?.lamination_status,
      job?.aqua_status,
      job?.pasting_status,
      job?.slitting_status,
    ],
  );
  const sectionLabel = (section: string) => SECTION_LABELS[section];

  // Sheet Quantity is ceil(Order QTY / UPS) whenever both are > 0.
  const orderSheetQty = orderSheetQuantity(orderPool.find((o) => o.id === watchedOrderId));
  const cuttingQtyFromOrder = hasAutoSheetQty || (orderSheetQty ?? 0) > 0;
  // "QTY (from X)": X is the stage before this one on this job card.
  const qtyFromLabel = (section: ProductionSection) => {
    const prev = activeSecs[activeSecs.indexOf(section) - 1];
    return `QTY (from ${prev ? sectionLabel(prev) : 'Cutting'})`;
  };

  const { data: customersData } = useQuery({
    queryKey: ['customers-for-job'],
    queryFn: () => customersApi.list({ page: 1, page_size: 500 }),
    enabled: can('customers.view'),
  });

  const { data: updateLogs, refetch: refetchLogs } = useQuery({
    queryKey: ['job-update-logs', id],
    queryFn: () => jobsApi.listUpdateLogs(Number(id), { limit: 200 }),
    enabled: isEdit && isAdminOrSuper,
  });

  // Hydrate the form once we have the job.
  useEffect(() => {
    if (!job) return;
    const j = job as unknown as Record<string, unknown>;
    // Cascade upstream net-qty values into downstream "qty in" fields if those
    // downstream fields are empty (e.g. when a section hasn't been touched yet).
    // This makes "QTY (from Printing)" show printing_net_qty automatically.
    const cascade: Record<string, unknown> = {};
    const jobActive = activeSections(job);
    const fwd: Array<[string, string]> = [];
    jobActive.forEach((sec, i) => {
      const nextSec = jobActive[i + 1];
      const src = sec === 'final_cutting' ? 'ready_qty' : SECTION_QTY_FIELDS[sec].net;
      const dst = nextSec ? SECTION_QTY_FIELDS[nextSec].qty : undefined;
      // Printing and Final Cutting take their input from other fields (below).
      if (src && dst && nextSec !== 'final_cutting' && nextSec !== 'printing') fwd.push([src, dst]);
    });
    for (const [src, dst] of fwd) {
      const dstVal = j[dst];
      const srcVal = j[src];
      if ((dstVal == null || dstVal === '' || dstVal === 0) && srcVal != null && srcVal !== '') {
        cascade[dst] = srcVal;
      }
    }
    // Operator-entered quantity fields show 0 (not blank) when nothing has been
    // recorded yet. Values already saved on the job are left untouched.
    const zeroed: Record<string, string | number> = {};
    for (const [field, zero] of Object.entries(ZERO_DEFAULTS)) {
      zeroed[field] = isBlank(j[field]) ? zero : (j[field] as string | number);
    }
    form.setFieldsValue({
      ...job,
      ...cascade,
      // Wastage defaults to 0 (not null) so Net QTY auto-computes correctly;
      // ink and packing counts default to 0 as well.
      ...zeroed,
      // Virtual UI-only display fields (mirror upstream values into the
      // "QTY (from X)" disabled inputs in Printing & Final Cutting).
      printing_qty_in:
        (cascade.printing_qty_in as number | undefined) ??
        (job.sheet_quantity || undefined),
      final_cutting_qty_in:
        (cascade.final_cutting_qty_in as number | undefined) ??
        (job.coating_net_qty || undefined),
      date: job.date ? dayjs(job.date) : null,
      delivery_date: job.delivery_date ? dayjs(job.delivery_date) : null,
      cards_per_sheet: job.cards_per_sheet ?? 2,
    });
    if (job.materials?.length) {
      setMaterialRows(
        job.materials.map((m, idx) => ({
          key: `${idx}`,
          material_id: m.material_id,
          quantity_assigned: m.quantity_assigned,
        })),
      );
    }
    // Show as many SP fields as already have a real value ('0' is just the default).
    const filledSp = ['ink_sp1', 'ink_sp2', 'ink_sp3', 'ink_sp4'].filter((k) => {
      const v = (job as unknown as Record<string, unknown>)[k];
      return !isBlank(v) && String(v) !== '0';
    }).length;
    setSpVisible(filledSp);
  }, [job, form]);

  // ── Initial routing on edit-load ──────────────────────────────────────
  // Decides which tab to open and which production panel to expand based on
  // the current state of the job. Runs ONCE when the job first loads.
  const initRoutedRef = useRef(false);
  useEffect(() => {
    if (!job || isViewOnly || initRoutedRef.current) return;
    initRoutedRef.current = true;
    const cuttingFilled =
      !!job.sheet_quantity && Number(job.sheet_quantity) > 0 && !!job.paper_type;
    const hasMaterials = !!job.materials && job.materials.length > 0;
    const cuttingComplete = cuttingFilled && hasMaterials;
    if (!cuttingComplete && canEditCutting) {
      // Cutting & Materials now lives on the Information tab.
      setActiveTab('information');
      return;
    }
    // Cutting is set up — go to the Production tab and expand the section
    // currently in progress (or the first non-completed one).
    setActiveTab('production');
    const j = job as unknown as Record<string, string | undefined>;
    const active = activeSections(job);
    const inProg = active.find((s) => j[`${s}_status`] === 'in_progress');
    const firstPending = active.find(
      (s) => (j[`${s}_status`] ?? 'pending') !== 'completed',
    );
    setActivePanels([inProg || firstPending || 'printing']);
  }, [job, isViewOnly, canEditCutting]);

  // Auto-promote Printing → 'in_progress' when cutting + materials are in
  // place but the printing section is still pending. Runs once.
  const autoPromotedRef = useRef(false);
  useEffect(() => {
    if (!job || isViewOnly || autoPromotedRef.current || !isEdit) return;
    const cuttingFilled =
      !!job.sheet_quantity && Number(job.sheet_quantity) > 0 && !!job.paper_type;
    const hasMaterials = !!job.materials && job.materials.length > 0;
    if (
      cuttingFilled &&
      hasMaterials &&
      (job.printing_status ?? 'pending') === 'pending'
    ) {
      autoPromotedRef.current = true;
      jobsApi
        .update(Number(id), { printing_status: 'in_progress' } as Partial<PrintJob>)
        .then(() => {
          queryClient.invalidateQueries({ queryKey: ['job', id] });
          queryClient.invalidateQueries({ queryKey: ['jobs'] });
          queryClient.invalidateQueries({ queryKey: ['order-linked-job'] });
        })
        .catch(() => {
          /* swallow — non-blocking */
        });
    }
  }, [job, isViewOnly, isEdit, id, queryClient]);

  // Walk the production stages in order and work out each stage's QTY in and
  // Net QTY. Wastage is taken from the Wastage Allowance first; the Net QTY
  // only drops by what the allowance could not cover. A stage that was already
  // Completed keeps the numbers it was closed with. Mirrors `_recompute_chain`
  // in the backend, which has the final say when the job card is saved.
  const recomputeChainFrom = (_from?: ProductionSection) => {
    const v = form.getFieldsValue(true) as Record<string, unknown>;
    const trail = allowanceTrail(v, activeSecs);
    const ups = Number(v.cards_per_sheet ?? 0);
    const patch: Record<string, unknown> = {};
    const read = (field?: string) => (field ? (field in patch ? patch[field] : v[field]) : undefined);
    let carried: number | undefined = Number(v.sheet_quantity ?? 0) || undefined;
    for (const sec of activeSecs) {
      const { qty, net } = SECTION_QTY_FIELDS[sec];
      const closed = (job as unknown as Record<string, string | undefined> | undefined)?.[`${sec}_status`] === 'completed';
      if (qty && !closed && carried) patch[qty] = carried;
      const qtyIn = qty ? Number(read(qty) ?? 0) || undefined : carried;
      if (net && !closed && qtyIn) patch[net] = Math.max(0, qtyIn - (trail[sec]?.deducted ?? 0));
      if (sec === 'final_cutting') {
        const sheets = Number(read('final_qty') ?? 0);
        const ready = sheets > 0 && ups > 0 ? sheets * ups : undefined;
        patch.ready_qty = ready;
        carried = ready;
      } else if (net) {
        carried = Number(read(net) ?? 0) || undefined;
      }
    }
    form.setFieldsValue(patch);
  };

  const onAnyValueChange = (changed: Record<string, unknown>) => {
    const keys = Object.keys(changed);
    if ('printing' in changed && !hasPrinting(form.getFieldValue('printing'))) {
      form.setFieldsValue({ printing_front: undefined, printing_back: undefined });
    }
    if ('hsl_coating' in changed) {
      const real = withoutNone(form.getFieldValue('hsl_coating'));
      if (real.length > 0) {
        form.setFieldValue('coating_type', real.join(', '));
      }
    }
    if ('quantity' in changed || 'cards_per_sheet' in changed) {
      const q = Number(form.getFieldValue('quantity') || 0);
      const u = Number(form.getFieldValue('cards_per_sheet') || 0);
      if (q > 0 && u > 0) {
        form.setFieldValue('sheet_quantity', Math.ceil(q / u));
      }
    }
    if (
      keys.some(
        (k) =>
          k === 'quantity' ||
          k === 'sheet_quantity' ||
          k === 'wastage_allowance' ||
          k === 'cards_per_sheet' ||
          k.endsWith('_wastage'),
      )
    ) {
      recomputeChainFrom();
    }
  };

  const toIsoOrNull = (val: unknown): string | null | undefined => {
    if (val === null || val === undefined || val === '') return null;
    if (dayjs.isDayjs(val)) return val.toISOString();
    if (typeof val === 'string') return val;
    return undefined;
  };

  // ── MUTATIONS ────────────────────────────────────────────────────────
  const buildPayload = (values: Record<string, unknown>): Partial<PrintJob> => {
    const merged = {
      ...(form.getFieldsValue(true) as Record<string, unknown>),
      ...values,
    };
    // Strip out UI-only virtual fields before sending to backend.
    const { printing_qty_in, final_cutting_qty_in, ready_qty, ...rest } = merged as Record<string, unknown> & {
      printing_qty_in?: number;
      final_cutting_qty_in?: number;
      ready_qty?: number;
    };
    const payload: Record<string, unknown> = {
      ...rest,
      date: toIsoOrNull(merged.date) ?? dayjs().toISOString(),
      delivery_date: toIsoOrNull(merged.delivery_date) ?? null,
    };
    // Lamination's Film / Gum may be filled from the allocation without the
    // panel ever being opened, so take them from the form directly.
    if (activeSecs.includes('lamination')) {
      for (const f of ['uv_film', 'uv_gum']) {
        const val = form.getFieldValue(f);
        if (!isBlank(val)) payload[f] = String(val);
      }
    }
    if (canEditCutting) {
      payload.materials = materialRows
        .filter((r) => r.material_id && r.quantity_assigned > 0)
        .map((r) => ({
          material_id: r.material_id,
          quantity_assigned: r.quantity_assigned,
        }));
    }
    return payload as Partial<PrintJob>;
  };

  // The job as loaded from the server; the form is re-filled from it on every fetch.
  const loadedJob = useMemo(
    () =>
      job && {
        ...(job as unknown as Record<string, unknown>),
        materials: (job.materials || []).map((m) => ({
          material_id: m.material_id,
          quantity_assigned: m.quantity_assigned,
        })),
      },
    [job],
  );
  const reloadJob = () => queryClient.invalidateQueries({ queryKey: ['job', id] });

  // Whether the signed-in user may update this production section right now.
  const canWorkOn = (section: ProductionSection) =>
    !isOperator || (myStages.includes(section) && job?.current_stage === section);

  // After an operator's save, a job card that moved on to a stage they do not
  // work on is no longer theirs: go back to their list.
  const leaveIfHandedOver = (saved: PrintJob | undefined) => {
    if (!isOperator || !saved?.current_stage || myStages.includes(saved.current_stage)) return false;
    message.info(
      saved.current_stage === 'done'
        ? `Job card #${saved.job_number} is finished.`
        : `Job card #${saved.job_number} moved on to ${sectionLabel(saved.current_stage as ProductionSection)}.`,
    );
    queryClient.removeQueries({ queryKey: ['job', id] });
    navigate('/jobs');
    return true;
  };

  const invalidateUnified = () => {
    queryClient.invalidateQueries({ queryKey: ['job-stages'] });
    queryClient.invalidateQueries({ queryKey: ['jobs'] });
    queryClient.invalidateQueries({ queryKey: ['job'] });
    queryClient.invalidateQueries({ queryKey: ['materials'] });
    queryClient.invalidateQueries({ queryKey: ['orders'] });
    queryClient.invalidateQueries({ queryKey: ['order'] });
    queryClient.invalidateQueries({ queryKey: ['orders-for-job'] });
    queryClient.invalidateQueries({ queryKey: ['order-for-job'] });
    queryClient.invalidateQueries({ queryKey: ['order-linked-job'] });
  };

  const saveMut = useMutation({
    mutationFn: async (values: Record<string, unknown>) => {
      const payload = buildPayload(values);
      return isEdit
        ? jobsApi.update(Number(id), payload, pickBase(loadedJob, payload))
        : jobsApi.create(payload);
    },
    onSuccess: (saved) => {
      message.success(isEdit ? 'Job updated' : 'Job created');
      invalidateUnified();
      if (isEdit && leaveIfHandedOver(saved)) return;
      // Saved: back to the job card list, not the same form, so it is clear the change went through.
      queryClient.removeQueries({ queryKey: ['job', id] });
      navigate('/jobs');
    },
    onError: (e: { response?: { data?: { detail?: string } } }) => {
      if (handleEditConflict(e, reloadJob)) return;
      message.error(e.response?.data?.detail || 'Failed to save');
    },
  });

  // Save only one section's fields (uses the same PUT endpoint with a partial payload).
  const sectionSaveMut = useMutation({
    mutationFn: async ({
      section,
      fields,
    }: {
      section: ProductionSection;
      fields: string[];
    }) => {
      if (!isEdit) throw new Error('Save the job first before updating sections');
      const v = form.getFieldsValue();
      const nextStatus = v[`${section}_status`] ?? 'pending';
      // Client-side guard: required numeric fields must be filled before
      // a section can be marked Completed (mirrors backend rule).
      if (nextStatus === 'completed') {
        const REQUIRED: Record<ProductionSection, string[]> = {
          printing: ['printing_net_qty', 'printing_wastage'],
          uv: ['uv_qty', 'uv_wastage', 'uv_net_qty'],
          lamination: ['lamination_qty', 'lamination_wastage', 'lamination_net_qty'],
          aqua: ['aqua_qty', 'aqua_wastage', 'aqua_net_qty'],
          punching: ['punching_qty', 'punching_wastage', 'punching_net_qty'],
          pasting: ['pasting_qty', 'pasting_wastage', 'pasting_net_qty'],
          slitting: ['slitting_qty', 'slitting_wastage', 'slitting_net_qty'],
          coating: ['coating_qty', 'coating_wastage', 'coating_net_qty'],
          final_cutting: ['final_cutting_wastage', 'final_qty'],
          packing: ['packing_qty'],
          transport: [],
        };
        const missing = (REQUIRED[section] || []).filter((f) => {
          const val = v[f];
          if (val === null || val === undefined || val === '') return true;
          // wastage may be 0 (no wastage); qty/net cannot be 0.
          if (!f.endsWith('_wastage') && Number(val) === 0) return true;
          return false;
        });
        if (missing.length) {
          const pretty = missing.map((m) => m.replace(/_/g, ' ')).join(', ');
          throw new Error(`Cannot mark Completed — please fill: ${pretty}.`);
        }
      }
      const partial: Record<string, unknown> = {};
      for (const f of fields) {
        if (v[f] !== undefined) partial[f] = v[f];
      }
      // The remaining allowance shown in every section depends on it.
      if (v.wastage_allowance !== undefined && v.wastage_allowance !== null) {
        partial.wastage_allowance = v.wastage_allowance;
      }
      partial[`${section}_status`] = nextStatus;
      return jobsApi.update(Number(id), partial as Partial<PrintJob>, pickBase(loadedJob, partial));
    },
    onSuccess: (data, vars) => {
      message.success(`${sectionLabel(vars.section)} saved`);
      invalidateUnified();
      if (leaveIfHandedOver(data as unknown as PrintJob)) return;
      // Submitting a finished stage returns to the job card list. Starting a stage stays
      // on the card, because its fields only unlock once it is In Progress.
      if ((data as unknown as Record<string, string>)[`${vars.section}_status`] === 'completed') {
        queryClient.removeQueries({ queryKey: ['job', id] });
        navigate('/jobs');
        return;
      }
      queryClient.setQueryData(['job', id], data);
      refetchLogs();
      // After a status change, expand whichever section is now 'in_progress'
      // (auto-promoted by the backend) and collapse the others. If none are
      // in progress, fall back to the first non-completed section, then to
      // 'printing' as a last resort.
      const j = (data ?? {}) as unknown as Record<string, string | undefined>;
      const savedActive = activeSections(data as unknown as PrintJob);
      const inProg = savedActive.find((s) => j[`${s}_status`] === 'in_progress');
      const firstPending = savedActive.find(
        (s) => (j[`${s}_status`] ?? 'pending') !== 'completed',
      );
      const target = inProg || firstPending || 'printing';
      setActivePanels([target]);
      // Scroll the section into view so mobile users see what just changed.
      setTimeout(() => {
        const el = document.querySelector(`.bv-section-anchor-${target}`);
        if (el && 'scrollIntoView' in el) {
          (el as HTMLElement).scrollIntoView({ behavior: 'smooth', block: 'start' });
        }
      }, 80);
    },
    onError: (e: { response?: { data?: { detail?: string } }; message?: string }) => {
      if (handleEditConflict(e, reloadJob)) return;
      message.error(e.response?.data?.detail || e.message || 'Failed to save section');
    },
  });

  // Auto-calc materials based on the current Cutting form values.
  const [calcSuggestions, setCalcSuggestions] = useState<MaterialCalcSuggestion[]>([]);
  const [sheetsRequired, setSheetsRequired] = useState<number | null>(null);
  const calcMut = useMutation({
    mutationFn: () => {
      const v = form.getFieldsValue();
      return jobsApi.calcMaterials({
        quantity: Number(v.quantity || 0),
        cards_per_sheet: Number(v.cards_per_sheet || 2),
        paper_gsm: v.paper_gsm || null,
        paper_type: v.paper_type || null,
        plate_quantity: Number(v.plate_quantity || 0),
      });
    },
    onSuccess: (resp) => {
      setCalcSuggestions(resp.suggestions);
      setSheetsRequired(resp.sheets_required);
      // Pre-fill the editable material rows from the matched suggestions.
      const next: MaterialRow[] = resp.suggestions
        .filter((s) => s.matched && s.material_id && s.suggested_quantity > 0)
        .map((s, idx) => ({
          key: `auto-${idx}-${s.material_id}`,
          material_id: s.material_id!,
          quantity_assigned: s.suggested_quantity,
        }));
      if (next.length) setMaterialRows(next);
      message.success(
        `Calculated. ${resp.sheets_required} sheets required (${resp.cards_per_sheet} cards/sheet).`,
      );
    },
    onError: (e: { response?: { data?: { detail?: string } } }) =>
      message.error(e.response?.data?.detail || 'Failed to calculate'),
  });

  const addMaterialRow = () =>
    setMaterialRows([
      ...materialRows,
      { key: Date.now().toString(), material_id: null, quantity_assigned: 0 },
    ]);
  const removeMaterialRow = (key: string) =>
    setMaterialRows(materialRows.filter((r) => r.key !== key));
  const updateMaterialRow = (key: string, field: string, value: unknown) =>
    setMaterialRows(
      materialRows.map((r) => (r.key === key ? { ...r, [field]: value } : r)),
    );

  // Shared fields read directly from the single `orders` table entry.
  const ORDER_DRIVEN_FIELDS = [
    'party_name',
    'customer_id',
    'job_name',
    'job_description',
    'quantity',
    'sheet_quantity',
    'card_size',
    'printing',
    'printing_front',
    'printing_back',
    'surface_finishing',
    'punching',
    'pasting',
    'hsl_coating',
    'coating_type',
    'paper_type',
    'paper_gsm',
    'full_size',
    'delivery_date',
    'instructions',
  ];

  const applyOrderToForm = (order: Order) => {
    const realHsl = withoutNone(order.hsl_coating);
    const patch: Record<string, unknown> = {
      order_id: order.id,
      party_name: order.customer_name || undefined,
      customer_id: order.customer_id ?? undefined,
      job_name: order.job_name || undefined,
      job_description: order.job_description || undefined,
      quantity: order.qty ?? undefined,
      sheet_quantity: orderSheetQuantity(order),
      card_size: order.job_size || undefined,
      full_size: order.job_size || undefined,
      printing: order.printing || undefined,
      printing_front: hasPrinting(order.printing) ? (order.printing_front ?? undefined) : undefined,
      printing_back: hasPrinting(order.printing) ? (order.printing_back ?? undefined) : undefined,
      // Keep the exact selections from `orders` (including "None of the above")
      // so Sales Order, Job Card, and Production show identical ticked options.
      surface_finishing: order.surface_finishing || [],
      punching: order.punching || [],
      pasting: order.pasting || [],
      hsl_coating: order.hsl_coating || [],
      coating_type: realHsl.length > 0 ? realHsl.join(', ') : undefined,
      paper_type: order.paper_type || undefined,
      paper_gsm: order.gsm != null ? String(order.gsm) : undefined,
      cards_per_sheet: order.ups ?? 2,
      delivery_date: order.deliver_by_date ? dayjs(order.deliver_by_date) : null,
      instructions: order.notes || undefined,
    };
    form.setFieldsValue(patch);
    setTimeout(() => recomputeChainFrom(), 0);
  };

  const handleOrderChange = async (orderId?: number | null, silent = false) => {
    if (!isEdit) {
      form.setFieldsValue({
        ...Object.fromEntries(ORDER_DRIVEN_FIELDS.map((f) => [f, undefined])),
        surface_finishing: [],
        punching: [],
        pasting: [],
        hsl_coating: [],
        cards_per_sheet: 2,
      });
    }
    if (!orderId) return;
    const cached = orderPool.find((o) => o.id === orderId);
    if (cached) applyOrderToForm(cached);
    try {
      const fresh = await ordersApi.get(orderId);
      applyOrderToForm(fresh);
      if (!silent) {
        message.success(`Loaded details from Sales Order #${fresh.order_number}`);
      }
    } catch {
      if (cached && !silent) {
        message.success(`Loaded details from Sales Order #${cached.order_number}`);
      }
    }
  };

  // Support `/jobs/new?order_id=X` links from Sales Orders.
  const prefilledOrderRef = useRef(false);
  useEffect(() => {
    if (isEdit || prefilledOrderRef.current) return;
    const paramId = Number(searchParams.get('order_id') || 0);
    if (paramId > 0) {
      prefilledOrderRef.current = true;
      form.setFieldValue('order_id', paramId);
      void handleOrderChange(paramId, true);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isEdit, searchParams, form]);

  // Film and Gum quantities allocated in Cutting & Materials (the inventory
  // rows), shown in the Lamination section so the operator knows what was issued.
  const allocatedByKeyword = (keyword: string) => {
    let total = 0;
    let unit = 'Kg';
    for (const row of materialRows) {
      const mat = (materials || []).find((m) => m.id === row.material_id);
      if (mat && mat.name.toLowerCase().includes(keyword)) {
        total += Number(row.quantity_assigned) || 0;
        if (mat.unit) unit = mat.unit;
      }
    }
    return total > 0 ? { total: Math.round(total * 1000) / 1000, unit } : null;
  };
  const allocatedFilm = allocatedByKeyword('film');
  const allocatedGum = allocatedByKeyword('gum');
  const allocatedNote = (a: { total: number; unit: string } | null) =>
    a ? <strong>{`Allocated: ${a.total.toLocaleString('en-IN')} ${a.unit}`}</strong> : undefined;

  // Fill Lamination's Film and Gum from the allocation. A value the operator
  // has typed over is left alone; one still holding the last auto-filled
  // figure follows later changes to the allocation.
  const autoFilled = useRef<Record<string, string>>({});
  const filmTotal = allocatedFilm?.total;
  const gumTotal = allocatedGum?.total;
  useEffect(() => {
    const patch: Record<string, string> = {};
    for (const [field, total] of [['uv_film', filmTotal], ['uv_gum', gumTotal]] as const) {
      if (!total) continue;
      const current = form.getFieldValue(field);
      if (isBlank(current) || current === autoFilled.current[field]) {
        patch[field] = String(total);
        autoFilled.current[field] = String(total);
      }
    }
    if (Object.keys(patch).length) form.setFieldsValue(patch);
  }, [filmTotal, gumTotal, form]);

  // Build section status map for the tab labels.
  // NOTE: this hook MUST be called before any early-return below to satisfy
  // React's Rules of Hooks (otherwise hook count differs between renders).
  const sectionStatuses: Record<ProductionSection, SectionStatus> = useMemo(() => {
    return {
      printing: (job?.printing_status as SectionStatus) || 'pending',
      uv: (job?.uv_status as SectionStatus) || 'pending',
      lamination: (job?.lamination_status as SectionStatus) || 'pending',
      aqua: (job?.aqua_status as SectionStatus) || 'pending',
      punching: (job?.punching_status as SectionStatus) || 'pending',
      pasting: (job?.pasting_status as SectionStatus) || 'pending',
      slitting: (job?.slitting_status as SectionStatus) || 'pending',
      coating: (job?.coating_status as SectionStatus) || 'pending',
      final_cutting: (job?.final_cutting_status as SectionStatus) || 'pending',
      packing: (job?.packing_status as SectionStatus) || 'pending',
      transport: (job?.transport_status as SectionStatus) || 'pending',
    };
  }, [job]);

  if (isEdit && isLoading) return <Spin style={{ display: 'block', margin: '100px auto' }} />;
  if (isEdit && jobLoadFailed) {
    const forbidden = (jobLoadError as { response?: { status?: number } })?.response?.status === 403;
    return (
      <Result
        status={forbidden ? '403' : 'error'}
        title={forbidden ? 'This job card is not at one of your stages' : 'Could not load this job card'}
        subTitle={forbidden ? 'You can open job cards that are waiting on the production stages assigned to you.' : undefined}
        extra={<Button type="primary" onClick={() => navigate('/jobs')}>Back to job cards</Button>}
      />
    );
  }

  const customers = customersData?.items || [];

  // ── RENDER HELPERS ────────────────────────────────────────────────────
  // Header shown inside each Collapse panel: section name + live status pill.
  const sectionPanelHeader = (section: ProductionSection) => (
    <div
      style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        gap: 8,
        flexWrap: 'wrap',
      }}
    >
      <Typography.Text strong style={{ fontSize: 15, color: '#003580' }}>
        {sectionLabel(section)}
      </Typography.Text>
      {statusTag(sectionStatuses[section])}
    </div>
  );

  // Wraps a production section's input fields so the data fields are
  // editable ONLY while the section is 'in_progress'. Pending sections (not
  // yet started) and completed sections (locked) both render read-only.
  // The status dropdown sits in sectionFooter outside this wrapper, so the
  // user can still flip a pending section to in_progress (or revert a
  // completed section), which then unlocks its fields.
  const SectionLock: React.FC<{ section: ProductionSection; children: React.ReactNode }> = ({
    section,
    children,
  }) => {
    const editable = sectionStatuses[section] === 'in_progress' && canWorkOn(section);
    return (
      <fieldset
        disabled={!editable}
        style={{ border: 'none', padding: 0, margin: 0, opacity: editable ? 1 : 0.7 }}
      >
        {children}
      </fieldset>
    );
  };

  // Footer (status selector + save button) shown at the bottom of each section.
  const sectionFooter = (section: ProductionSection, fields: string[]) => {
    // Chronological gate: forward moves require all prior sections to be 'completed'.
    const idx = activeSecs.indexOf(section);
    const priorSections = activeSecs.slice(0, idx);
    const blockingSection = priorSections.find((s) => sectionStatuses[s] !== 'completed');
    const currentStatus = sectionStatuses[section] || 'pending';
    const isLocked = !!blockingSection && currentStatus !== 'completed';
    const lockMsg = blockingSection
      ? `Complete ${sectionLabel(blockingSection)} first before updating ${sectionLabel(section)}.`
      : '';
    if (isViewOnly) {
      return (
        <div style={{ marginTop: 16, paddingTop: 12, borderTop: '1px dashed #e6e6e6', display: 'flex', justifyContent: 'flex-end' }}>
          {statusTag(currentStatus)}
        </div>
      );
    }
    return (
    <div
      style={{
        marginTop: 16,
        paddingTop: 12,
        borderTop: '1px dashed #e6e6e6',
        display: 'flex',
        gap: 8,
        flexDirection: isMobile ? 'column' : 'row',
        alignItems: isMobile ? 'stretch' : 'center',
        justifyContent: 'flex-end',
      }}
    >
      {isLocked && (
        <Alert
          type="warning"
          showIcon
          message={lockMsg}
          style={{ flex: 1, padding: '4px 12px' }}
        />
      )}
      <Form.Item
        name={`${section}_status`}
        label="Section Status"
        getValueProps={(v: string | undefined) => ({ value: v === 'pending' ? undefined : v })}
        style={{ marginBottom: 0, flex: isMobile ? '1 1 auto' : '0 0 220px' }}
      >
        <Select
          options={STATUS_OPTIONS}
          placeholder="Select status"
          disabled={isLocked || sectionSaveMut.isPending || !canWorkOn(section)}
          loading={sectionSaveMut.isPending}
          onChange={(val) => {
            // Auto-save the section as soon as the status changes — no extra button click.
            // Defer one tick so the form state has the new value before mutate reads it.
            setTimeout(() => {
              form.setFieldValue(`${section}_status`, val);
              sectionSaveMut.mutate({ section, fields });
            }, 0);
          }}
        />
      </Form.Item>
    </div>
    );
  };

  const materialColumns = [
    {
      title: 'Material',
      key: 'material',
      width: '45%',
      render: (_: unknown, r: MaterialRow) => (
        <Select
          showSearch
          optionFilterProp="label"
          value={r.material_id}
          onChange={(v) => updateMaterialRow(r.key, 'material_id', v)}
          options={(materials || []).map((m) => ({
            label: `${m.name} (${m.current_stock.toFixed(2)} ${m.unit} available)`,
            value: m.id,
          }))}
          style={{ width: '100%' }}
          placeholder="Select inventory item"
          disabled={!canEditCutting}
        />
      ),
    },
    {
      title: 'Quantity to Assign',
      key: 'qty',
      width: '40%',
      render: (_: unknown, r: MaterialRow) => {
        const mat = (materials || []).find((m) => m.id === r.material_id);
        return (
          <InputNumber
            min={0.001}
            precision={3}
            value={r.quantity_assigned}
            onChange={(v) =>
              updateMaterialRow(r.key, 'quantity_assigned', Number(v) || 0)
            }
            style={{ width: '100%' }}
            addonAfter={mat?.unit || ''}
            disabled={!canEditCutting}
          />
        );
      },
    },
    {
      title: '',
      key: 'actions',
      width: '15%',
      render: (_: unknown, r: MaterialRow) => (
        <Button
          type="text"
          danger
          onClick={() => removeMaterialRow(r.key)}
          disabled={!canEditCutting}
        >
          Remove
        </Button>
      ),
    },
  ];

  // ── TAB CONTENTS ──────────────────────────────────────────────────────

  // Tick boxes on Production sections, shown read-only from the unified `orders` row.
  const orderChoices = (title: string, category: string, values?: string[]) =>
    values && values.length > 0 ? (
      <div className="bv-readonly-check" style={{ marginBottom: 12 }}>
        <Typography.Text strong style={{ display: 'block', marginBottom: 4, fontSize: 15 }}>
          {title}
        </Typography.Text>
        <DropdownCheckboxGroup category={category} value={values} withNone disabled />
      </div>
    ) : null;

  const readonlyCheckClass = !canEditInformation || isViewOnly ? 'bv-readonly-check' : undefined;

  const informationTab = (
    <>
      {!isEdit && (
        <Alert
          type={watchedOrderId ? 'success' : 'info'}
          showIcon
          style={{ marginBottom: 12 }}
          message={
            watchedOrderId
              ? cuttingQtyFromOrder
                ? 'Loaded from the sales order entry. Any changes saved here update the same database entry. Next, enter CTP Plate, Plate QTY and Materials below.'
                : 'Loaded from the sales order entry. Next, enter Sheet Quantity, CTP Plate and Plate QTY in Cutting & Materials below.'
              : 'Select the confirmed sales order first. Its details are read from and saved to the same order entry.'
          }
        />
      )}
      <Row gutter={16}>
        <Col xs={24} sm={12}>
          <Form.Item
            name="order_id"
            label="Linked Order"
            rules={[{ required: !isEdit, message: 'Select the sales order for this job card' }]}
          >
            <Select
              showSearch
              optionFilterProp="label"
              placeholder={isEdit ? 'Linked sales order' : 'Select a confirmed sales order'}
              onChange={(val) => { void handleOrderChange(val); }}
              disabled={isEdit || !canEditInformation}
              options={orderPool
                .filter((o) => {
                  // Allow currently-linked order even if its status changed afterwards.
                  if (job?.order_id && o.id === job.order_id) return true;
                  // Otherwise only show confirmed orders not already initialized as a job card.
                  return o.status === 'confirmed' && !o.print_job_id;
                })
                .map((o) => ({
                  label: [`#${o.order_number}`, o.customer_name || o.supplier_name || 'N/A', o.job_name]
                    .filter(Boolean)
                    .join(' — '),
                  value: o.id,
                }))}
            />
          </Form.Item>
        </Col>
        <Col xs={24} sm={6}>
          <Form.Item name="date" label="Date" rules={[{ required: true }]}>
            <DatePicker style={{ width: '100%' }} format="DD/MM/YYYY" disabled={!canEditInformation} />
          </Form.Item>
        </Col>
        <Col xs={24} sm={6}>
          <Form.Item name="delivery_date" label="Delivery Date">
            <DatePicker style={{ width: '100%' }} format="DD/MM/YYYY" disabled={!canEditInformation} />
          </Form.Item>
        </Col>
      </Row>

      <Row gutter={16}>
        <Col xs={24} sm={12}>
          <Form.Item name="party_name" label="Party Name" rules={[{ required: true }]}>
            <Select
              showSearch
              allowClear
              optionFilterProp="label"
              placeholder="Select or type party name"
              disabled={!canEditInformation}
              options={customers.map((c) => ({ label: c.name, value: c.name }))}
              onChange={(val) => {
                const cust = customers.find((c) => c.name === val);
                if (cust) form.setFieldsValue({ customer_id: cust.id });
              }}
            />
          </Form.Item>
          <Form.Item name="customer_id" hidden>
            <Input />
          </Form.Item>
        </Col>
        <Col xs={24} sm={12}>
          <Form.Item name="job_name" label="Job Name" rules={[{ required: true }]}>
            <Input placeholder="e.g. Dr.Brite scrubber card" disabled={!canEditInformation} />
          </Form.Item>
        </Col>
      </Row>

      <Row gutter={16}>
        <Col xs={24} sm={6}>
          <Form.Item name="job_description" label="Job Description">
            <DropdownAutoComplete
              category="job_description"
              placeholder="Select job description"
              disabled={!canEditInformation}
            />
          </Form.Item>
        </Col>
        <Col xs={24} sm={6}>
          <Form.Item name="quantity" label="Order QTY" rules={[{ required: true }]}>
            <InputNumber
              min={1}
              style={{ width: '100%' }}
              placeholder="Order quantity"
              disabled={!canEditInformation}
            />
          </Form.Item>
        </Col>
        <Col xs={24} sm={6}>
          <Form.Item name="card_size" label="Job Size">
            <DropdownAutoComplete category="print_size" placeholder="e.g. 7.5 x 12" disabled={!canEditInformation} />
          </Form.Item>
        </Col>
        <Col xs={24} sm={6}>
          <Form.Item name="printing" label="Printing">
            <DropdownAutoComplete
              category="printing"
              placeholder="e.g. 4 + 1 Col"
              extraOptions={[{ value: NONE_LABEL, label: NONE_LABEL }]}
              disabled={!canEditInformation}
            />
          </Form.Item>
          {hasPrinting(watchedPrinting) && (
            <Row gutter={8}>
              <Col span={12}>
                <Form.Item name="printing_front" label="Front">
                  <InputNumber min={0} max={99} precision={0} style={{ width: '100%' }} disabled={!canEditInformation} placeholder="-" />
                </Form.Item>
              </Col>
              <Col span={12}>
                <Form.Item name="printing_back" label="Back">
                  <InputNumber min={0} max={99} precision={0} style={{ width: '100%' }} disabled={!canEditInformation} placeholder="-" />
                </Form.Item>
              </Col>
            </Row>
          )}
        </Col>
      </Row>

      <Form.Item
        name="surface_finishing"
        label="Surface and Finishing"
        normalize={normalizeFinishes}
        className={readonlyCheckClass}
      >
        <Checkbox.Group
          options={[...SURFACE_FINISHING_OPTIONS, { value: NONE_VALUE, label: NONE_LABEL }]}
          disabled={!canEditInformation}
        />
      </Form.Item>
      <Form.Item name="punching" label="Punching" className={readonlyCheckClass}>
        <DropdownCheckboxGroup category="punching" withNone disabled={!canEditInformation} />
      </Form.Item>
      <Form.Item name="pasting" label="Pasting" className={readonlyCheckClass}>
        <DropdownCheckboxGroup category="pasting" withNone single disabled={!canEditInformation} />
      </Form.Item>
      <Form.Item name="hsl_coating" label="HSL Coating" hidden={!showHslField} className={readonlyCheckClass}>
        <DropdownCheckboxGroup category="hsl_coating" withNone disabled={!canEditInformation} />
      </Form.Item>

      <Form.Item name="instructions" label="Instructions">
        <Input.TextArea rows={2} placeholder="Special instructions..." disabled={!canEditInformation} />
      </Form.Item>
    </>
  );

  const cuttingTab = (
    <>
      <Divider orientation="left" style={{ marginTop: 8 }}>Cutting & Materials</Divider>
      <Row gutter={16}>
        <Col xs={24} sm={6}>
          <Form.Item name="paper_type" label="Paper Type">
            <DropdownAutoComplete category="paper_type" placeholder="e.g. Duplex G/B" disabled={!canEditCutting} />
          </Form.Item>
        </Col>
        <Col xs={24} sm={6}>
          <Form.Item name="paper_gsm" label="Paper GSM">
            <Input placeholder="e.g. 300" disabled={!canEditCutting} />
          </Form.Item>
        </Col>
        <Col xs={24} sm={6}>
          <Form.Item name="printing_size" label="Printing Size">
            <DropdownAutoComplete category="print_size" placeholder="e.g. 14 x 24" disabled={!canEditCutting} />
          </Form.Item>
        </Col>
        <Col xs={24} sm={6}>
          <Form.Item name="full_size" label="Job Size">
            <DropdownAutoComplete category="print_size" placeholder="e.g. 25 x 36" disabled={!canEditCutting} />
          </Form.Item>
        </Col>
      </Row>

      <Row gutter={16}>
        <Col xs={24} sm={6}>
          <Form.Item
            name="cards_per_sheet"
            label={
              <Tooltip title="How many cards fit on a single paper sheet (UPS / imposition).">
                Cards per Sheet
              </Tooltip>
            }
          >
            <InputNumber min={1} max={100} style={{ width: '100%' }} disabled={!canEditCutting} />
          </Form.Item>
        </Col>
        <Col xs={24} sm={6}>
          <Form.Item
            name="sheet_quantity"
            label="Sheet Quantity"
            extra={cuttingQtyFromOrder ? 'Order QTY ÷ Cards per Sheet (auto)' : undefined}
          >
            <InputNumber
              min={0}
              style={{ width: '100%' }}
              placeholder="Sheets to print"
              disabled={!canEditCutting || cuttingQtyFromOrder}
            />
          </Form.Item>
        </Col>
        <Col xs={24} sm={6}>
          <Form.Item
            name="wastage_allowance"
            label="Wastage Allowance"
            extra="Sheets the operators may waste before the sheet quantity starts dropping"
          >
            <InputNumber
              min={0}
              precision={0}
              style={{ width: '100%' }}
              placeholder="Sheets allowed to waste"
              disabled={!canEditCutting}
            />
          </Form.Item>
        </Col>
        <Col xs={24} sm={6}>
          <Form.Item name="ctp_plate_type" label="CTP Plate">
            <DropdownAutoComplete category="plate_type" placeholder="NEW / REPEAT" disabled={!canEditCutting} />
          </Form.Item>
        </Col>
        <Col xs={24} sm={6}>
          <Form.Item name="plate_quantity" label="Plate QTY">
            <InputNumber min={0} style={{ width: '100%' }} disabled={!canEditCutting} />
          </Form.Item>
        </Col>
      </Row>

      {/* ── Auto-calc inventory ── */}
      <div
        style={{
          marginTop: 8,
          marginBottom: 12,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          flexWrap: 'wrap',
          gap: 8,
        }}
      >
        <Typography.Text strong style={sectionStyle}>
          INVENTORY (auto-calculated)
        </Typography.Text>
        <Space>
          <Button
            type="primary"
            icon={<ThunderboltOutlined />}
            onClick={() => calcMut.mutate()}
            loading={calcMut.isPending}
            disabled={!canEditCutting}
          >
            Auto-Calculate
          </Button>
          <Button icon={<PlusOutlined />} onClick={addMaterialRow} disabled={!canEditCutting}>
            Add Row
          </Button>
        </Space>
      </div>

      {sheetsRequired !== null && (
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 12, borderRadius: 8 }}
          message={
            <Space size="middle" wrap>
              <Statistic
                title="Sheets Required"
                value={sheetsRequired}
                valueStyle={{ fontSize: 18, color: '#003580' }}
              />
              <Typography.Text type="secondary">
                {form.getFieldValue('quantity')} cards ÷ {form.getFieldValue('cards_per_sheet')} per sheet
              </Typography.Text>
            </Space>
          }
        />
      )}

      {calcSuggestions.length > 0 && (
        <Row gutter={[12, 12]} style={{ marginBottom: 16 }}>
          {calcSuggestions.map((s, i) => {
            const lowStock = s.matched && s.available_stock < s.suggested_quantity;
            return (
              <Col xs={24} sm={12} md={8} lg={6} key={i}>
                <Card
                  size="small"
                  styles={{
                    body: { padding: 12 },
                  }}
                  style={{
                    borderRadius: 8,
                    borderLeft: `3px solid ${
                      !s.matched ? '#faad14' : lowStock ? '#ff4d4f' : '#52c41a'
                    }`,
                    height: '100%',
                  }}
                >
                  <Typography.Text type="secondary" style={{ fontSize: 11, textTransform: 'uppercase', letterSpacing: 0.4 }}>
                    {s.name}
                  </Typography.Text>
                  <div style={{ display: 'flex', alignItems: 'baseline', gap: 4, marginTop: 4 }}>
                    <Typography.Text strong style={{ fontSize: 20, color: '#003580' }}>
                      {s.suggested_quantity.toLocaleString(undefined, { maximumFractionDigits: 3 })}
                    </Typography.Text>
                    <Typography.Text type="secondary" style={{ fontSize: 13 }}>
                      {s.unit}
                    </Typography.Text>
                  </div>
                  <div style={{ marginTop: 6, fontSize: 12 }}>
                    {!s.matched ? (
                      <Tag color="orange" style={{ margin: 0 }}>
                        {s.note || 'No match in inventory'}
                      </Tag>
                    ) : lowStock ? (
                      <Tag color="red" style={{ margin: 0 }}>
                        Low: {s.available_stock.toLocaleString()} {s.unit}
                      </Tag>
                    ) : (
                      <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                        Stock: {s.available_stock.toLocaleString()} {s.unit}
                      </Typography.Text>
                    )}
                  </div>
                </Card>
              </Col>
            );
          })}
        </Row>
      )}

      <Table
        dataSource={materialRows}
        columns={materialColumns}
        rowKey="key"
        pagination={false}
        size="small"
        scroll={{ x: 500 }}
        locale={{
          emptyText: <Empty description='No materials assigned. Click "Auto-Calculate" or "Add Row".' />,
        }}
      />
    </>
  );

  // The Wastage Allowance as this section sees it: read-only, colour coded by
  // how much of the allocation is left once this section's wastage is counted.
  const allowanceRow = (section: ProductionSection) => (
    <Form.Item noStyle shouldUpdate>
      {() => {
        const values = form.getFieldsValue(true) as Record<string, unknown>;
        const allocated = Math.max(0, Number(values.wastage_allowance ?? 0));
        const step = allowanceTrail(values, activeSecs)[section];
        if (!step) return null;
        const tone = allowanceTone(step.left, allocated);
        const colors = ALLOWANCE_COLORS[tone];
        const pct = allocated > 0 ? Math.round((step.left / allocated) * 100) : null;
        const fmt = (n: number) => n.toLocaleString('en-IN');
        return (
          <Row gutter={16} align="middle">
            <Col xs={24} sm={8}>
              <Form.Item label="Wastage Allowance (left)">
                <Input
                  readOnly
                  value={`${fmt(step.left)}${pct !== null ? `  (${pct}%)` : ''}`}
                  style={{
                    background: colors.bg,
                    borderColor: colors.border,
                    color: colors.text,
                    fontWeight: 700,
                  }}
                />
              </Form.Item>
            </Col>
            <Col xs={24} sm={16}>
              <Typography.Text type="secondary" style={{ fontSize: 13 }}>
                Allocated {fmt(allocated)} sheets
                {step.available !== allocated ? ` · ${fmt(step.available)} left when this section started` : ''}
                {step.deducted > 0
                  ? ` · allowance used up, ${fmt(step.deducted)} sheets taken off the sheet quantity here`
                  : ''}
              </Typography.Text>
            </Col>
          </Row>
        );
      }}
    </Form.Item>
  );

  // Printing front / back come from the sales order and are read-only here.
  const PRINTING_FIELDS = [
    'printing_wastage',
    'printing_net_qty',
    'ink_c',
    'ink_m',
    'ink_y',
    'ink_k',
    'ink_sp1',
    'ink_sp2',
    'ink_sp3',
    'ink_sp4',
  ];
  const printingTab = (
    <>
      <SectionLock section="printing">
      {hasPrinting(watchedPrinting) && (
        <Row gutter={16}>
          <Col xs={12} sm={6}>
            <Form.Item label="Front">
              <InputNumber value={watchedPrintingFront ?? undefined} style={{ width: '100%' }} disabled placeholder="-" />
            </Form.Item>
          </Col>
          <Col xs={12} sm={6}>
            <Form.Item label="Back">
              <InputNumber value={watchedPrintingBack ?? undefined} style={{ width: '100%' }} disabled placeholder="-" />
            </Form.Item>
          </Col>
        </Row>
      )}
      <Row gutter={16}>
        <Col xs={12} sm={6}>
          <Form.Item name="printing_qty_in" label="Sheet Quantity">
            <InputNumber style={{ width: '100%' }} disabled />
          </Form.Item>
        </Col>
        <Col xs={12} sm={6}>
          <Form.Item name="printing_wastage" label="Wastage">
            <InputNumber min={0} style={{ width: '100%' }} placeholder="Wastage" />
          </Form.Item>
        </Col>
        <Col xs={12} sm={6}>
          <Form.Item name="printing_net_qty" label="Net QTY (auto)">
            <InputNumber style={{ width: '100%' }} disabled />
          </Form.Item>
        </Col>
      </Row>

      {allowanceRow('printing')}
      <Typography.Text strong style={{ display: 'block', margin: '8px 0' }}>
        INK CONSUMPTION in Kg
      </Typography.Text>
      <Row gutter={16}>
        <Col xs={12} sm={4}>
          <Form.Item name="ink_c" label="C">
            <Input placeholder="C" />
          </Form.Item>
        </Col>
        <Col xs={12} sm={4}>
          <Form.Item name="ink_m" label="M">
            <Input placeholder="M" />
          </Form.Item>
        </Col>
        <Col xs={12} sm={4}>
          <Form.Item name="ink_y" label="Y">
            <Input placeholder="Y" />
          </Form.Item>
        </Col>
        <Col xs={12} sm={4}>
          <Form.Item name="ink_k" label="K">
            <Input placeholder="K" />
          </Form.Item>
        </Col>
        {[1, 2, 3, 4].map((n) =>
          spVisible >= n ? (
            <Col xs={12} sm={4} key={`sp-${n}`}>
              <Form.Item name={`ink_sp${n}`} label={`SP${n}`}>
                <Input placeholder={`Special ${n}`} />
              </Form.Item>
            </Col>
          ) : null,
        )}
      </Row>
      {spVisible < 4 && (
        <Button
          icon={<PlusOutlined />}
          onClick={() => {
            const next = Math.min(4, spVisible + 1);
            setSpVisible(next);
            // A newly added special colour starts at 0 like the other inks.
            if (isBlank(form.getFieldValue(`ink_sp${next}`))) {
              form.setFieldValue(`ink_sp${next}`, '0');
            }
          }}
          style={{ marginBottom: 8 }}
        >
          Add Special Color
        </Button>
      )}
      </SectionLock>
      {sectionFooter('printing', PRINTING_FIELDS)}
    </>
  );

  const surfaceChoices = watchedSurface ?? [];
  // Qty / Wastage / Net QTY, common to UV/Drip, Lamination and Aqua.
  const surfaceQtyRow = (section: 'uv' | 'lamination' | 'aqua') => (
    <>
    <Row gutter={16}>
      <Col xs={12} sm={8}>
        <Form.Item name={`${section}_qty`} label={qtyFromLabel(section)}>
          <InputNumber style={{ width: '100%' }} disabled />
        </Form.Item>
      </Col>
      <Col xs={12} sm={8}>
        <Form.Item name={`${section}_wastage`} label="Wastage">
          <InputNumber min={0} style={{ width: '100%' }} />
        </Form.Item>
      </Col>
      <Col xs={12} sm={8}>
        <Form.Item name={`${section}_net_qty`} label="Net QTY (auto)">
          <InputNumber style={{ width: '100%' }} disabled />
        </Form.Item>
      </Col>
    </Row>
    {allowanceRow(section)}
    </>
  );
  // Food Grade appears in a surface section only if OGR was ticked on the order.
  const foodGradeRow = surfaceChoices.includes('ogr') ? (
    <Row gutter={16}>
      <Col xs={12} sm={12}>
        <Form.Item name="food_grade" label="OGR CONSUMPTION in Ltr">
          <Input placeholder="Ltr" />
        </Form.Item>
      </Col>
    </Row>
  ) : null;

  const UV_FIELDS = [
    'uv_qty',
    'uv_wastage',
    'uv_net_qty',
    'gloss_uv',
    'matt_uv',
    'drip',
    'food_grade',
  ];
  const uvTab = (
    <>
      <SectionLock section="uv">
      {surfaceQtyRow('uv')}
      <Row gutter={16}>
        <Col xs={12} sm={8}>
          <Form.Item name="gloss_uv" label="Gloss UV CONSUMPTION in Ltr">
            <Input placeholder="Ltr" />
          </Form.Item>
        </Col>
        <Col xs={12} sm={8}>
          <Form.Item name="matt_uv" label="Matt UV CONSUMPTION in Ltr">
            <Input placeholder="Ltr" />
          </Form.Item>
        </Col>
        <Col xs={12} sm={8}>
          <Form.Item name="drip" label="Drip CONSUMPTION in Ltr">
            <Input placeholder="Ltr" />
          </Form.Item>
        </Col>
      </Row>
      {foodGradeRow}
      </SectionLock>
      {sectionFooter('uv', UV_FIELDS)}
    </>
  );

  const LAMINATION_FIELDS = [
    'lamination_qty',
    'lamination_wastage',
    'lamination_net_qty',
    'uv_film',
    'uv_gum',
    'food_grade',
  ];
  const laminationTab = (
    <>
      <SectionLock section="lamination">
      {surfaceQtyRow('lamination')}
      <Row gutter={16}>
        <Col xs={12} sm={12}>
          <Form.Item
            name="uv_film"
            label={<strong>Film CONSUMPTION in Kg</strong>}
            extra={allocatedNote(allocatedFilm)}
          >
            <Input placeholder="Kg" style={{ fontWeight: 700 }} />
          </Form.Item>
        </Col>
        <Col xs={12} sm={12}>
          <Form.Item
            name="uv_gum"
            label={<strong>Gum CONSUMPTION in Kg</strong>}
            extra={allocatedNote(allocatedGum)}
          >
            <Input placeholder="Kg" style={{ fontWeight: 700 }} />
          </Form.Item>
        </Col>
      </Row>
      {foodGradeRow}
      </SectionLock>
      {sectionFooter('lamination', LAMINATION_FIELDS)}
    </>
  );

  const AQUA_FIELDS = ['aqua_qty', 'aqua_wastage', 'aqua_net_qty', 'aqua', 'food_grade'];
  const aquaTab = (
    <>
      <SectionLock section="aqua">
      {surfaceQtyRow('aqua')}
      <Row gutter={16}>
        <Col xs={12} sm={12}>
          <Form.Item name="aqua" label="Chemical CONSUMPTION in Ltr">
            <Input placeholder="Ltr" />
          </Form.Item>
        </Col>
      </Row>
      {foodGradeRow}
      </SectionLock>
      {sectionFooter('aqua', AQUA_FIELDS)}
    </>
  );

  const PUNCHING_FIELDS = [
    'punching_qty',
    'punching_wastage',
    'punching_net_qty',
  ];
  const punchingTab = (
    <>
      <SectionLock section="punching">
      {orderChoices('Punching', 'punching', watchedPunching)}
      <Row gutter={16}>
        <Col xs={12} sm={8}>
          <Form.Item name="punching_qty" label={qtyFromLabel('punching')}>
            <InputNumber style={{ width: '100%' }} disabled />
          </Form.Item>
        </Col>
        <Col xs={12} sm={8}>
          <Form.Item name="punching_wastage" label="Wastage">
            <InputNumber min={0} style={{ width: '100%' }} />
          </Form.Item>
        </Col>
        <Col xs={12} sm={8}>
          <Form.Item name="punching_net_qty" label="Net QTY (auto)">
            <InputNumber style={{ width: '100%' }} disabled />
          </Form.Item>
        </Col>
      </Row>
      {allowanceRow('punching')}
      </SectionLock>
      {sectionFooter('punching', PUNCHING_FIELDS)}
    </>
  );

  const PASTING_FIELDS = ['pasting_qty', 'pasting_wastage', 'pasting_net_qty'];
  const pastingTab = (
    <>
      <SectionLock section="pasting">
      {orderChoices('Pasting', 'pasting', watchedPasting)}
      <Row gutter={16}>
        <Col xs={12} sm={8}>
          <Form.Item name="pasting_qty" label={qtyFromLabel('pasting')}>
            <InputNumber style={{ width: '100%' }} disabled />
          </Form.Item>
        </Col>
        <Col xs={12} sm={8}>
          <Form.Item name="pasting_wastage" label="Wastage">
            <InputNumber min={0} style={{ width: '100%' }} />
          </Form.Item>
        </Col>
        <Col xs={12} sm={8}>
          <Form.Item name="pasting_net_qty" label="Net QTY (auto)">
            <InputNumber style={{ width: '100%' }} disabled />
          </Form.Item>
        </Col>
      </Row>
      {allowanceRow('pasting')}
      </SectionLock>
      {sectionFooter('pasting', PASTING_FIELDS)}
    </>
  );

  const SLITTING_FIELDS = ['slitting_qty', 'slitting_wastage', 'slitting_net_qty'];
  const slittingTab = (
    <>
      <SectionLock section="slitting">
      <Row gutter={16}>
        <Col xs={12} sm={8}>
          <Form.Item name="slitting_qty" label={qtyFromLabel('slitting')}>
            <InputNumber style={{ width: '100%' }} disabled />
          </Form.Item>
        </Col>
        <Col xs={12} sm={8}>
          <Form.Item name="slitting_wastage" label="Wastage">
            <InputNumber min={0} style={{ width: '100%' }} />
          </Form.Item>
        </Col>
        <Col xs={12} sm={8}>
          <Form.Item name="slitting_net_qty" label="Net QTY (auto)">
            <InputNumber style={{ width: '100%' }} disabled />
          </Form.Item>
        </Col>
      </Row>
      {allowanceRow('slitting')}
      </SectionLock>
      {sectionFooter('slitting', SLITTING_FIELDS)}
    </>
  );

  const COATING_FIELDS = [
    'coating_qty',
    'coating_wastage',
    'coating_net_qty',
    'coating_type',
    'thinner',
  ];
  const coatingTab = (
    <>
      <SectionLock section="coating">
      {orderChoices('HSL Coating', 'hsl_coating', watchedHsl)}
      <Row gutter={16}>
        <Col xs={12} sm={8}>
          <Form.Item name="coating_qty" label={qtyFromLabel('coating')}>
            <InputNumber style={{ width: '100%' }} disabled />
          </Form.Item>
        </Col>
        <Col xs={12} sm={8}>
          <Form.Item name="coating_wastage" label="Wastage">
            <InputNumber min={0} style={{ width: '100%' }} />
          </Form.Item>
        </Col>
        <Col xs={12} sm={8}>
          <Form.Item name="coating_net_qty" label="Net QTY (auto)">
            <InputNumber style={{ width: '100%' }} disabled />
          </Form.Item>
        </Col>
      </Row>
      {allowanceRow('coating')}
      <Row gutter={16}>
        <Col xs={12} sm={12}>
          <Form.Item
            name="coating_type"
            label="Coating Type"
            extra={realHslChoices.length > 0 ? 'From the HSL Coating on this order' : undefined}
          >
            {realHslChoices.length > 0 ? (
              <ReadOnlyText />
            ) : (
              <Input placeholder="Coating type" />
            )}
          </Form.Item>
        </Col>
        {needsThinner && (
          <Col xs={12} sm={12}>
            <Form.Item name="thinner" label="Thinner CONSUMPTION in Ltr">
              <Input placeholder="Ltr" />
            </Form.Item>
          </Col>
        )}
      </Row>
      </SectionLock>
      {sectionFooter('coating', COATING_FIELDS)}
    </>
  );

  const FINAL_CUTTING_FIELDS = ['final_cutting_wastage', 'final_qty'];
  const finalCuttingTab = (
    <>
      <SectionLock section="final_cutting">
      <Row gutter={16}>
        <Col xs={12} sm={8}>
          <Form.Item name="final_cutting_qty_in" label="QTY (from Coating)">
            <InputNumber style={{ width: '100%' }} disabled />
          </Form.Item>
        </Col>
        <Col xs={12} sm={8}>
          <Form.Item name="final_cutting_wastage" label="Wastage">
            <InputNumber min={0} style={{ width: '100%' }} />
          </Form.Item>
        </Col>
        <Col xs={12} sm={8}>
          <Form.Item name="final_qty" label={`${finalReadyQtyLabel(watchedJobDescription)} (auto)`}>
            <InputNumber style={{ width: '100%' }} disabled />
          </Form.Item>
        </Col>
      </Row>
      {allowanceRow('final_cutting')}
      </SectionLock>
      <Divider orientation="left" plain style={{ margin: '4px 0 12px' }}>
        {readyQtyLabel(watchedJobDescription)}
      </Divider>
      <Row gutter={16} align="middle">
        <Col xs={12} sm={8}>
          <Form.Item
            name="ready_qty"
            label={
              <Tooltip title="Calculated automatically and cannot be edited. This is the quantity delivered and billed to the customer.">
                {`${readyQtyLabel(watchedJobDescription)} (auto)`}
              </Tooltip>
            }
          >
            <InputNumber
              style={{ width: '100%' }}
              disabled
              formatter={(v) => (v == null || v === '' ? '' : Number(v).toLocaleString('en-IN'))}
            />
          </Form.Item>
        </Col>
        <Col xs={24} sm={16}>
          <Form.Item noStyle shouldUpdate={(a, b) => a.final_qty !== b.final_qty || a.cards_per_sheet !== b.cards_per_sheet}>
            {() => (
              <Typography.Text type="secondary">
                = {finalReadyQtyLabel(watchedJobDescription)} {Number(form.getFieldValue('final_qty') || 0).toLocaleString('en-IN')} sheets ×{' '}
                {form.getFieldValue('cards_per_sheet') || 0} cards per sheet (UPS). Delivered and billed quantity.
              </Typography.Text>
            )}
          </Form.Item>
        </Col>
      </Row>
      {sectionFooter('final_cutting', FINAL_CUTTING_FIELDS)}
    </>
  );

  const PACKING_FIELDS = ['packing_qty', 'packing_bundles', 'packing_boxes'];
  const packingTab = (
    <>
      <SectionLock section="packing">
      {allowanceRow('packing')}
      <Row gutter={16}>
        <Col xs={12} sm={8}>
          <Form.Item name="packing_qty" label={`QTY (from ${readyQtyLabel(watchedJobDescription)})`}>
            <InputNumber style={{ width: '100%' }} disabled />
          </Form.Item>
        </Col>
        <Col xs={12} sm={8}>
          <Form.Item name="packing_bundles" label="Bundles">
            <Input placeholder="Bundles" />
          </Form.Item>
        </Col>
        <Col xs={12} sm={8}>
          <Form.Item name="packing_boxes" label="Boxes">
            <Input placeholder="Boxes" />
          </Form.Item>
        </Col>
      </Row>
      </SectionLock>
      {sectionFooter('packing', PACKING_FIELDS)}
    </>
  );

  const TRANSPORT_FIELDS = ['transporter', 'tempo', 'transport_address'];
  const transportTab = (
    <>
      <SectionLock section="transport">
      {allowanceRow('transport')}
      <Row gutter={16}>
        <Col xs={12} sm={12}>
          <Form.Item name="transporter" label="Transporter">
            <Input placeholder="Transporter name" />
          </Form.Item>
        </Col>
        <Col xs={12} sm={12}>
          <Form.Item name="tempo" label="Tempo">
            <Input placeholder="Tempo" />
          </Form.Item>
        </Col>
      </Row>
      <Form.Item name="transport_address" label="Address">
        <Input.TextArea rows={2} placeholder="Delivery address" />
      </Form.Item>
      </SectionLock>
      {sectionFooter('transport', TRANSPORT_FIELDS)}
    </>
  );

  const logsTab = (
    <Card size="small" bordered>
      <Space style={{ marginBottom: 12 }}>
        <Typography.Text strong>Job Card Update Logs</Typography.Text>
        <Button size="small" icon={<ReloadOutlined />} onClick={() => refetchLogs()}>
          Refresh
        </Button>
      </Space>
      {!updateLogs?.length ? (
        <Empty description="No updates yet" />
      ) : (
        <Timeline
          mode="left"
          items={updateLogs.map((log) => ({
            color:
              log.section === 'cutting' || log.section === 'information' ? 'gold' : 'blue',
            label: (
              <div style={{ fontSize: 12 }}>
                <div>{dayjs(log.created_at).format('DD MMM YYYY, HH:mm')}</div>
                <Tag style={{ marginTop: 4 }}>
                  {SECTION_LABELS[log.section] || log.section}
                </Tag>
              </div>
            ),
            children: (
              <div>
                <div style={{ marginBottom: 4 }}>
                  <Typography.Text strong>{log.user_email || 'Unknown user'}</Typography.Text>
                  {log.user_role && (
                    <Tag color="purple" style={{ marginLeft: 6 }}>
                      {log.user_role}
                    </Tag>
                  )}
                </div>
                <div style={{ fontSize: 12 }}>
                  {Object.entries(log.changes).map(([field, change]) => (
                    <div key={field} style={{ marginBottom: 2 }}>
                      <Typography.Text code>{field}</Typography.Text>:{' '}
                      <Typography.Text delete type="secondary">
                        {String(change.old ?? '∅')}
                      </Typography.Text>{' '}
                      →{' '}
                      <Typography.Text strong>
                        {String(change.new ?? '∅')}
                      </Typography.Text>
                    </div>
                  ))}
                </div>
              </div>
            ),
          }))}
        />
      )}
    </Card>
  );

  // Decorate each production section as a Collapse panel — far less cluttered
  // than nested tabs and naturally mobile-friendly.
  const productionTab = (
    <Collapse
      accordion={isMobile}
      activeKey={activePanels}
      onChange={(k) => setActivePanels(Array.isArray(k) ? k : [k])}
      bordered={false}
      style={{ background: 'transparent' }}
      items={activeSecs.map((s) => ({
        key: s,
        label: sectionPanelHeader(s),
        // Used by sectionSaveMut.onSuccess to scroll the panel into view.
        className: `bv-section-anchor-${s}`,
        style: {
          marginBottom: 12,
          borderRadius: 8,
          border: '1px solid #f0f0f0',
          background: '#fff',
          overflow: 'hidden',
        },
        children:
          s === 'printing' ? printingTab :
          s === 'uv' ? uvTab :
          s === 'lamination' ? laminationTab :
          s === 'aqua' ? aquaTab :
          s === 'punching' ? punchingTab :
          s === 'pasting' ? pastingTab :
          s === 'slitting' ? slittingTab :
          s === 'coating' ? coatingTab :
          s === 'final_cutting' ? finalCuttingTab :
          s === 'packing' ? packingTab :
          transportTab,
      }))}
    />
  );

  return (
    <div>
      {/* Order choices are shown as ticked checkboxes the operator cannot change.
          Keep them readable instead of the washed-out disabled look. */}
      <style>{`
        .bv-readonly-check .ant-checkbox-wrapper-disabled,
        .bv-readonly-check .ant-checkbox-wrapper-disabled span { color: rgba(0, 0, 0, 0.88) !important; cursor: default; }
        .bv-readonly-check .ant-checkbox-disabled .ant-checkbox-inner { border-color: #8c8c8c; background-color: #fff; }
        .bv-readonly-check .ant-checkbox-disabled.ant-checkbox-checked .ant-checkbox-inner { background-color: #1677ff; border-color: #1677ff; }
        .bv-readonly-check .ant-checkbox-disabled.ant-checkbox-checked .ant-checkbox-inner::after { border-color: #fff; }
      `}</style>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12, marginBottom: 12, flexWrap: 'wrap' }}>
        <Space wrap>
          <Button icon={<ArrowLeftOutlined />} onClick={() => navigate('/jobs')}>
            Back to Jobs
          </Button>
          <Typography.Title level={4} style={{ margin: 0 }}>
            {isViewOnly
              ? `View Job Card #${job?.job_number ?? ''}`
              : isEdit
              ? `Edit Job Card #${job?.job_number ?? ''}`
              : 'New Job Card'}
          </Typography.Title>
          {isViewOnly && <Tag color="blue">Read-only</Tag>}
        </Space>
        {isEdit && job?.order_number && can('orders.view') && (
          <Button icon={<FileTextOutlined />} onClick={() => navigate(`/orders/${job.id}/edit?type=sale`)}>
            Sales Order #{job.order_number}
          </Button>
        )}
      </div>

      {isOperator && (
        <Alert
          style={{ marginBottom: 12 }}
          type="info"
          showIcon
          message={
            job?.current_stage && myStages.includes(job.current_stage)
              ? `You are working on the ${sectionLabel(job.current_stage as ProductionSection)} stage. Everything else on this job card is read-only.`
              : 'Operator view: this job card is read-only for you.'
          }
        />
      )}

      <Card>
        <Form
          form={form}
          layout="vertical"
          disabled={isViewOnly}
          initialValues={{
            date: dayjs(),
            cards_per_sheet: 2,
            plate_quantity: 0,
            wastage_allowance: 0,
            // Operator-entered quantity fields (wastage, ink C/M/Y/K, bundles,
            // boxes) default to 0 so Net QTY = QTY out of the box.
            ...ZERO_DEFAULTS,
          }}
          onFinish={(v) => saveMut.mutate(v)} onFinishFailed={notifyMissingFields()}
          onValuesChange={onAnyValueChange}
        >
          <Tabs
            activeKey={activeTab}
            onChange={setActiveTab}
            tabBarGutter={isMobile ? 8 : undefined}
            size={isMobile ? 'small' : 'middle'}
            items={[
              {
                key: 'information',
                label: 'Information',
                forceRender: true,
                children: (
                  <>
                    {informationTab}
                    {cuttingTab}
                  </>
                ),
              },
              { key: 'production', label: 'Production', forceRender: true, children: productionTab },
              ...(isAdminOrSuper
                ? [{
                    key: 'logs',
                    label: (
                      <Space size={6}>
                        <HistoryOutlined />
                        Update Logs
                      </Space>
                    ),
                    children: logsTab,
                    disabled: !isEdit,
                  }]
                : []),
            ]}
          />

          <div
            style={{
              display: 'flex',
              gap: 8,
              justifyContent: 'flex-end',
              marginTop: 12,
              flexDirection: isMobile ? 'column-reverse' : 'row',
            }}
          >
            <Button onClick={() => navigate('/jobs')} block={isMobile}>
              {isViewOnly ? 'Close' : 'Cancel'}
            </Button>
            {!isViewOnly && (
              <Button type="primary" htmlType="submit" loading={saveMut.isPending} block={isMobile}>
                {isEdit ? 'Save All Changes' : 'Create Job'}
              </Button>
            )}
          </div>
        </Form>
      </Card>
    </div>
  );
}
