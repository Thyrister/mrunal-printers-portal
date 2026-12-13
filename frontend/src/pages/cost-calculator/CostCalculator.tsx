import React, { useEffect, useState } from 'react';
import {
  Card, Form, Input, InputNumber, Button, Row, Col, Table, Tabs, Typography,
  Space, Popconfirm, message, Tag, Drawer, Divider, Tooltip, Statistic, Grid, Empty,
} from 'antd';
import {
  CalculatorOutlined, SaveOutlined, FilePdfOutlined, DeleteOutlined,
  ReloadOutlined, EditOutlined, PlusOutlined,
} from '@ant-design/icons';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import dayjs from 'dayjs';
import {
  costCalculatorApi, CostCalcInputs, CostCalcResults, CostCalculation, CostCalcRate,
} from '../../api/costCalculator';
import { notifyMissingFields } from '../../utils/formValidation';

const { Title, Text } = Typography;
const { useBreakpoint } = Grid;

// ── Defaults ────────────────────────────────────────────
const DEFAULTS: CostCalcInputs = {
  carton_name: '',
  no_of_cartons: 30000, no_of_colours: 4, gsm_of_duplex: 400,
  sheet_length: 20, sheet_width: 30, fitting_per_sheet: 2, wastage_pct: 3,
  cost_of_duplex: 85, plate_cost: 500, printing_cost_per_col_per_1000: 280,
  lam_film_length: 20, lam_film_width: 30, lam_cost: 0.0035,
  punching_cost_per_1000: 500, pasting_cost_per_1000: 350, e_flute_per_sheet: 0,
  margin_pct: 25, packing_forwarding: 2500, punch_cost: 6000,
  transport: 1600, box_rate: 35, notes: '',
};

const fmt = (n: any, d = 2) =>
  n === null || n === undefined || isNaN(Number(n))
    ? '-'
    : Number(n).toLocaleString('en-IN', { minimumFractionDigits: d, maximumFractionDigits: d });
const money = (n: any) => (n === null || n === undefined ? '-' : `₹${fmt(n, 2)}`);

// Coerce empty/null numeric fields to 0 so backend never sees null on a required Decimal.
function sanitize(v: CostCalcInputs): CostCalcInputs {
  const o: any = { ...v };
  Object.keys(DEFAULTS).forEach((k) => {
    if (k === 'carton_name' || k === 'notes') return;
    if (o[k] === null || o[k] === undefined || o[k] === '') o[k] = 0;
    else o[k] = Number(o[k]);
  });
  return o;
}

// ── Sectioned Inputs (cleaner visual grouping) ─────────
type FieldDef = { name: keyof CostCalcInputs; label: string; suffix?: string; precision?: number; step?: number };

const SECTIONS: { title: string; fields: FieldDef[] }[] = [
  {
    title: 'Job Details',
    fields: [
      { name: 'no_of_cartons', label: 'No. of Cartons' },
      { name: 'no_of_colours', label: 'No. of Colours' },
      { name: 'fitting_per_sheet', label: 'Fitting / Sheet' },
      { name: 'wastage_pct', label: 'Wastage', suffix: '%', step: 0.5, precision: 2 },
    ],
  },
  {
    title: 'Sheet & Paper',
    fields: [
      { name: 'gsm_of_duplex', label: 'GSM of Duplex' },
      { name: 'sheet_length', label: 'Sheet Length', suffix: 'in', step: 0.5, precision: 2 },
      { name: 'sheet_width', label: 'Sheet Width', suffix: 'in', step: 0.5, precision: 2 },
      { name: 'cost_of_duplex', label: 'Cost of Duplex', suffix: '₹/Kg' },
    ],
  },
  {
    title: 'Printing',
    fields: [
      { name: 'plate_cost', label: 'Plate Cost', suffix: '₹/Col' },
      { name: 'printing_cost_per_col_per_1000', label: 'Printing /Col/1000', suffix: '₹' },
    ],
  },
  {
    title: 'Lamination',
    fields: [
      { name: 'lam_film_length', label: 'Lam. Film Length', suffix: 'in', step: 0.5, precision: 2 },
      { name: 'lam_film_width', label: 'Lam. Film Width', suffix: 'in', step: 0.5, precision: 2 },
      { name: 'lam_cost', label: 'Laminating Cost', suffix: '₹', step: 0.0001, precision: 4 },
    ],
  },
  {
    title: 'Finishing',
    fields: [
      { name: 'punching_cost_per_1000', label: 'Punching/Stamping /1000', suffix: '₹' },
      { name: 'pasting_cost_per_1000', label: 'Pasting /1000', suffix: '₹' },
      { name: 'e_flute_per_sheet', label: 'E-Flute / Sheet', suffix: '₹', step: 0.01, precision: 2 },
    ],
  },
  {
    title: 'Margin, Packing & Transport',
    fields: [
      { name: 'margin_pct', label: 'Margin', suffix: '%', step: 0.5, precision: 2 },
      { name: 'packing_forwarding', label: 'Packing & Forwarding', suffix: '₹' },
      { name: 'punch_cost', label: 'Punch Cost (one-time)', suffix: '₹' },
      { name: 'transport', label: 'Transport', suffix: '₹' },
      { name: 'box_rate', label: 'Box Rate', suffix: '₹' },
    ],
  },
];

// ── Calculator Tab ──────────────────────────────────────
function CalculatorTab({
  initial, editingId, onSaved, onClear,
}: {
  initial: CostCalcInputs;
  editingId: number | null;
  onSaved: (rec: CostCalculation) => void;
  onClear: () => void;
}) {
  const [form] = Form.useForm<CostCalcInputs>();
  const [values, setValues] = useState<CostCalcInputs>(initial);
  const [results, setResults] = useState<CostCalcResults | null>(null);
  const screens = useBreakpoint();
  const isMobile = !screens.md;
  const qc = useQueryClient();

  useEffect(() => {
    form.setFieldsValue(initial);
    setValues(initial);
  }, [initial, form]);

  // Debounced live preview
  useEffect(() => {
    const t = setTimeout(async () => {
      try {
        const r = await costCalculatorApi.preview(
          sanitize({ ...values, carton_name: values.carton_name || 'preview' })
        );
        setResults(r);
      } catch {/* ignore preview errors */}
    }, 250);
    return () => clearTimeout(t);
  }, [values]);

  const saveMut = useMutation({
    mutationFn: (data: CostCalcInputs) => {
      const clean = sanitize(data);
      return editingId ? costCalculatorApi.update(editingId, clean) : costCalculatorApi.create(clean);
    },
    onSuccess: (rec) => {
      message.success(editingId ? 'Calculation updated' : 'Calculation saved');
      qc.invalidateQueries({ queryKey: ['cost-calc-list'] });
      onSaved(rec);
    },
    onError: (e: any) => {
      const detail = e?.response?.data?.detail;
      const msg = typeof detail === 'string'
        ? detail
        : Array.isArray(detail)
          ? detail.map((d: any) => `${d.loc?.join('.')}: ${d.msg}`).join(' • ')
          : (e?.message || 'Failed to save');
      message.error(msg);
      // eslint-disable-next-line no-console
      console.error('Cost Calc save error:', e?.response || e);
    },
  });

  const renderField = (f: FieldDef) => (
    <Col key={f.name as string} xs={12} sm={12} md={8} lg={8} xl={8}>
      <Form.Item name={f.name} label={f.label} style={{ marginBottom: 12 }}>
        <InputNumber
          style={{ width: '100%' }}
          step={f.step ?? 1}
          precision={f.precision}
          addonAfter={f.suffix}
          min={0}
        />
      </Form.Item>
    </Col>
  );

  return (
    <Form
      form={form}
      layout="vertical"
      initialValues={initial}
      onValuesChange={(_, all) => setValues({ ...values, ...all })}
      onFinish={(v) => saveMut.mutate(v)} onFinishFailed={notifyMissingFields()}
      requiredMark={false}
    >
      <Row gutter={[16, 16]}>
        {/* Inputs */}
        <Col xs={24} lg={14}>
          <Card
            size="small"
            bodyStyle={{ padding: 16 }}
            title={
              <Space size={6}>
                <span>Inputs</span>
                {editingId && <Tag color="blue">Editing #{editingId}</Tag>}
              </Space>
            }
            extra={
              <Button
                size={isMobile ? 'small' : 'middle'}
                icon={<ReloadOutlined />}
                onClick={() => { form.resetFields(); setValues(DEFAULTS); onClear(); }}
              >
                Reset
              </Button>
            }
          >
            <Form.Item
              name="carton_name"
              label="Carton Name"
              rules={[{ required: true, message: 'Please enter a carton name' }]}
              style={{ marginBottom: 16 }}
            >
              <Input placeholder="e.g. 2 Pack" size="large" />
            </Form.Item>

            {SECTIONS.map((sec, idx) => (
              <div key={sec.title} style={{ marginBottom: idx === SECTIONS.length - 1 ? 0 : 8 }}>
                <Divider orientation="left" plain style={{ margin: '8px 0 12px' }}>
                  <Text type="secondary" style={{ fontSize: 12, textTransform: 'uppercase', letterSpacing: 0.5 }}>
                    {sec.title}
                  </Text>
                </Divider>
                <Row gutter={[12, 0]}>{sec.fields.map(renderField)}</Row>
              </div>
            ))}

            <Form.Item name="notes" label="Notes" style={{ marginTop: 8 }}>
              <Input.TextArea rows={2} placeholder="Internal remarks (optional)" />
            </Form.Item>

            <Space style={{ marginTop: 8 }} wrap>
              <Button
                type="primary"
                size="large"
                htmlType="submit"
                icon={<SaveOutlined />}
                loading={saveMut.isPending}
                block={isMobile}
              >
                {editingId ? 'Update Calculation' : 'Save Calculation'}
              </Button>
              {editingId && <Button size="large" onClick={onClear}>Cancel Edit</Button>}
            </Space>
          </Card>
        </Col>

        {/* Live Results */}
        <Col xs={24} lg={10}>
          <Card
            size="small"
            title="Live Results"
            bodyStyle={{ padding: 16 }}
            style={isMobile ? {} : { position: 'sticky', top: 12 }}
          >
            {!results ? (
              <Empty description="Adjust inputs to compute" />
            ) : (
              <ResultsView results={results} boxRate={values.box_rate} transport={values.transport} />
            )}
          </Card>
        </Col>
      </Row>
    </Form>
  );
}

// ── Results panel ──────────────────────────────────────
function ResultsView({
  results, boxRate, transport,
}: {
  results: CostCalcResults;
  boxRate: number;
  transport: number;
}) {
  const r = results;

  return (
    <>
      {/* Headline cards */}
      <Row gutter={[8, 8]} style={{ marginBottom: 12 }}>
        <Col span={12}>
          <Card size="small" bodyStyle={{ padding: 10, background: '#fff8e1', borderRadius: 6 }}>
            <Statistic title="Cost / Carton" value={r.cost_per_carton} prefix="₹" precision={2} />
          </Card>
        </Col>
        <Col span={12}>
          <Card size="small" bodyStyle={{ padding: 10, background: '#e6f7ff', borderRadius: 6 }}>
            <Statistic title="Grand Total" value={r.grand_total} prefix="₹" precision={2} />
          </Card>
        </Col>
        <Col span={12}>
          <Card size="small" bodyStyle={{ padding: 10 }}>
            <Statistic title="Total Sheets" value={r.total_sheets} precision={0} />
          </Card>
        </Col>
        <Col span={12}>
          <Card size="small" bodyStyle={{ padding: 10 }}>
            <Statistic title="Total Weight" value={r.total_weight} suffix="Kg" precision={2} />
          </Card>
        </Col>
      </Row>

      <KVList
        title="Costs Breakdown"
        items={[
          ['Total Duplex Cost', money(r.total_duplex_cost)],
          ['Total Plate Cost', money(r.total_plate_cost)],
          ['Total Printing Cost', money(r.total_printing_cost)],
          ['Lamination Cost', money(r.lamination_cost)],
          ['Punching Cost', money(r.punching_cost)],
          ['Pasting Cost', money(r.pasting_cost)],
          ['E-Flute Cost', money(r.e_flute_cost)],
          ['Total Material Cost', money(r.total_material_cost)],
          ['Total Labour Cost', money(r.total_labour_cost)],
          ['Total Mfg. Cost', money(r.total_mfg_cost)],
          ['Margin (₹)', money(r.margin_rs)],
        ]}
      />

      <Divider style={{ margin: '14px 0 8px' }}>Cost Summary &amp; GST</Divider>
      <Table
        size="small"
        pagination={false}
        rowKey="key"
        scroll={{ x: 'max-content' }}
        dataSource={[
          { key: 'duplex', label: 'Duplex (12% GST)', s: r.summary?.duplex },
          { key: 'plate', label: 'Plate (18% GST)', s: r.summary?.plate },
          { key: 'printing', label: 'Printing (18% GST)', s: r.summary?.printing },
          { key: 'labour', label: 'Labour (Punch+Paste+E-Flute)', s: r.summary?.labour },
          { key: 'rms', label: 'Raw Material Subtotal', s: r.summary?.raw_material_subtotal },
          { key: 'transport', label: 'Transport', s: r.summary?.transport },
          { key: 'subtotal', label: 'Subtotal', s: r.summary?.subtotal },
          { key: 'margin_15', label: 'Margin (15%)', s: r.summary?.margin_15 },
          { key: 'grand', label: 'Grand Total', s: r.summary?.grand },
        ]}
        columns={[
          { title: 'Component', dataIndex: 'label', key: 'label' },
          { title: 'Total', key: 'total', align: 'right', render: (_, row: any) => row.s?.total != null ? money(row.s.total) : '—' },
          { title: '/ Sheet', key: 'ps', align: 'right', render: (_, row: any) => row.s?.per_sheet != null ? fmt(row.s.per_sheet, 4) : '—' },
          { title: '/ Box', key: 'pb', align: 'right', render: (_, row: any) => row.s?.per_box != null ? fmt(row.s.per_box, 4) : '—' },
          { title: 'GST', key: 'gst', align: 'right', render: (_, row: any) => row.s?.gst != null ? fmt(row.s.gst, 4) : '—' },
        ]}
      />

      <Divider style={{ margin: '14px 0 8px' }}>Outer Box (display only)</Divider>
      <KVList
        items={[
          ['Box Qty (Cartons / 1200)', fmt(r.box_qty, 4)],
          ['Box Rate', money(boxRate)],
          ['Box Total', money(r.box_total)],
          ['Transport', money(transport)],
          ['Box + Transport', money(r.box_grand_total)],
        ]}
      />
    </>
  );
}

function KVList({ title, items }: { title?: string; items: [string, React.ReactNode][] }) {
  return (
    <div>
      {title && (
        <Text type="secondary" style={{ fontSize: 12, textTransform: 'uppercase', letterSpacing: 0.5 }}>{title}</Text>
      )}
      <div style={{ marginTop: title ? 8 : 0 }}>
        {items.map(([k, v], i) => (
          <Row key={i} gutter={8} style={{ padding: '6px 0', borderBottom: i === items.length - 1 ? 'none' : '1px dashed #f0f0f0' }}>
            <Col span={14}><Text>{k}</Text></Col>
            <Col span={10} style={{ textAlign: 'right' }}><Text strong>{v}</Text></Col>
          </Row>
        ))}
      </div>
    </div>
  );
}

// ── History Tab ────────────────────────────────────────
async function downloadCalcPdf(rec: CostCalculation) {
  try {
    const blob = await costCalculatorApi.downloadPdf(rec.id);
    const url = window.URL.createObjectURL(new Blob([blob], { type: 'application/pdf' }));
    const safe = (rec.carton_name || 'quotation').replace(/[^a-z0-9]+/gi, '_');
    const a = document.createElement('a');
    a.href = url;
    a.download = `Quotation_${safe}_${rec.id}.pdf`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => window.URL.revokeObjectURL(url), 1000);
  } catch (e: any) {
    message.error(e?.response?.data?.detail || 'Failed to download PDF');
  }
}

function HistoryTab({ onEdit }: { onEdit: (rec: CostCalculation) => void }) {
  const [search, setSearch] = useState('');
  const screens = useBreakpoint();
  const isMobile = !screens.md;
  const qc = useQueryClient();
  const { data = [], isLoading } = useQuery({
    queryKey: ['cost-calc-list', search],
    queryFn: () => costCalculatorApi.list(search || undefined),
  });

  const delMut = useMutation({
    mutationFn: (id: number) => costCalculatorApi.remove(id),
    onSuccess: () => { message.success('Deleted'); qc.invalidateQueries({ queryKey: ['cost-calc-list'] }); },
  });

  if (isMobile) {
    return (
      <Card size="small" bodyStyle={{ padding: 12 }} title={
        <Input.Search allowClear placeholder="Search carton…" onSearch={setSearch} />
      }>
        {isLoading ? <Empty /> : data.length === 0 ? <Empty description="No saved calculations yet" /> : (
          <Space direction="vertical" style={{ width: '100%' }} size={10}>
            {data.map((rec) => (
              <Card key={rec.id} size="small" hoverable bodyStyle={{ padding: 12 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 8 }}>
                  <div style={{ minWidth: 0, flex: 1 }}>
                    <Space size={6}>
                      <Text strong>#{rec.id}</Text>
                      <Text strong style={{ fontSize: 14 }}>{rec.carton_name}</Text>
                    </Space>
                    <div style={{ fontSize: 12, color: '#8c8c8c', marginTop: 2 }}>
                      {dayjs(rec.created_at).format('DD MMM YYYY HH:mm')}
                    </div>
                    <div style={{ marginTop: 8, display: 'flex', gap: 12, flexWrap: 'wrap' }}>
                      <Statistic title="Cartons" value={rec.no_of_cartons} valueStyle={{ fontSize: 14 }} />
                      <Statistic title="Cost / Carton" value={rec.results?.cost_per_carton} prefix="₹" precision={2} valueStyle={{ fontSize: 14 }} />
                      <Statistic title="Grand Total" value={rec.results?.grand_total} prefix="₹" precision={2} valueStyle={{ fontSize: 14 }} />
                    </div>
                  </div>
                </div>
                <Space style={{ marginTop: 10 }} wrap>
                  <Button icon={<EditOutlined />} size="small" onClick={() => onEdit(rec)}>Edit</Button>
                  <Button icon={<FilePdfOutlined />} size="small" onClick={() => downloadCalcPdf(rec)}>PDF</Button>
                  <Popconfirm title="Delete this calculation?" onConfirm={() => delMut.mutate(rec.id)}>
                    <Button danger icon={<DeleteOutlined />} size="small">Delete</Button>
                  </Popconfirm>
                </Space>
              </Card>
            ))}
          </Space>
        )}
      </Card>
    );
  }

  return (
    <Card size="small" extra={
      <Input.Search
        allowClear placeholder="Search carton name…"
        onSearch={setSearch} style={{ width: 240 }}
      />
    }>
      <Table
        rowKey="id"
        loading={isLoading}
        dataSource={data}
        columns={[
          { title: 'ID', dataIndex: 'id', width: 70 },
          { title: 'Carton', dataIndex: 'carton_name' },
          { title: 'Cartons', dataIndex: 'no_of_cartons', align: 'right', render: (v) => fmt(v, 0) },
          { title: 'Cost / Carton', key: 'cpc', align: 'right', render: (_, r) => money(r.results?.cost_per_carton) },
          { title: 'Grand Total', key: 'gt', align: 'right', render: (_, r) => money(r.results?.grand_total) },
          { title: 'Created', dataIndex: 'created_at', render: (v) => dayjs(v).format('DD/MM/YYYY HH:mm') },
          {
            title: 'Actions', key: 'a', width: 180, render: (_, rec) => (
              <Space>
                <Tooltip title="Edit"><Button icon={<EditOutlined />} size="small" onClick={() => onEdit(rec)} /></Tooltip>
                <Tooltip title="Download PDF">
                  <Button icon={<FilePdfOutlined />} size="small" onClick={() => downloadCalcPdf(rec)} />
                </Tooltip>
                <Popconfirm title="Delete this calculation?" onConfirm={() => delMut.mutate(rec.id)}>
                  <Button danger icon={<DeleteOutlined />} size="small" />
                </Popconfirm>
              </Space>
            ),
          },
        ]}
        pagination={{ pageSize: 20 }}
        scroll={{ x: 800 }}
      />
    </Card>
  );
}

// ── Rates Tab ──────────────────────────────────────────
const CATEGORIES: Record<string, string> = {
  uv: 'UV',
  drip_off: 'Drip Off',
  uv_printing: 'UV Printing',
  aquas_varnish: 'Aquas Varnish',
  silver_lam: 'Silver Lamination',
  plate: 'Plate',
  gold_foiling: 'Gold Foiling',
  gold_foiling_die: 'Gold Foiling Die',
  e_flute_corrugation: 'E-Flute Corrugation',
  coating: 'Coating',
  thinner: 'Thinner',
  printing_ink: 'Printing Ink',
};

const SEED_RATES: Omit<CostCalcRate, 'id' | 'created_at' | 'updated_at'>[] = [
  { category: 'uv', name: 'UV', length: 18, width: 25, qty: null, unit: 'Sq Inch', rate: 31, notes: null },
  { category: 'drip_off', name: 'Drip Off', length: 18, width: 25, qty: null, unit: 'Sq Inch', rate: 0.6, notes: null },
  { category: 'uv_printing', name: '5000 Qty', length: null, width: null, qty: 5000, unit: 'per col', rate: 600, notes: null },
  { category: 'uv_printing', name: '3000 Qty', length: null, width: null, qty: 3000, unit: 'per col', rate: 800, notes: null },
  { category: 'uv_printing', name: '2000 Qty', length: null, width: null, qty: 2000, unit: 'per col', rate: 900, notes: null },
  { category: 'uv_printing', name: '1000 Qty', length: null, width: null, qty: 1000, unit: 'per col', rate: 1000, notes: null },
  { category: 'aquas_varnish', name: 'Size 21x32', length: 21, width: 32, qty: null, unit: 'Sq Inch', rate: 350, notes: null },
  { category: 'silver_lam', name: 'Silver Lamination', length: null, width: null, qty: null, unit: 'Sq Inch', rate: 0.45, notes: null },
  { category: 'plate', name: 'Plate (per col.)', length: null, width: null, qty: null, unit: 'each', rate: 450, notes: null },
  { category: 'gold_foiling', name: 'Gold Foiling', length: null, width: null, qty: null, unit: 'Sq Inch', rate: 0.175, notes: null },
  { category: 'gold_foiling_die', name: 'Gold Foiling Die', length: null, width: null, qty: null, unit: 'Sq Inch', rate: 3.25, notes: null },
  { category: 'e_flute_corrugation', name: '15 X 20.5', length: 15, width: 20.5, qty: null, unit: 'per sheet', rate: 5, notes: null },
  { category: 'e_flute_corrugation', name: '19 X 25', length: 19, width: 25, qty: null, unit: 'per sheet', rate: 6.7, notes: null },
  { category: 'e_flute_corrugation', name: '23 X 30', length: 23, width: 30, qty: null, unit: 'per sheet', rate: 10.65, notes: null },
  { category: 'coating', name: 'Drum (per 35 lit)', length: null, width: null, qty: 35, unit: 'litre', rate: 160, notes: null },
  { category: 'thinner', name: 'Thinner (per 7500 sheets)', length: null, width: null, qty: 7500, unit: 'litre', rate: 110, notes: null },
  { category: 'printing_ink', name: 'C', length: null, width: null, qty: null, unit: 'Kg', rate: 4, notes: null },
  { category: 'printing_ink', name: 'M', length: null, width: null, qty: null, unit: 'Kg', rate: 36, notes: null },
  { category: 'printing_ink', name: 'Y', length: null, width: null, qty: null, unit: 'Kg', rate: 41, notes: null },
  { category: 'printing_ink', name: 'K', length: null, width: null, qty: null, unit: 'Kg', rate: 5, notes: null },
];

function RatesTab() {
  const qc = useQueryClient();
  const screens = useBreakpoint();
  const isMobile = !screens.md;
  const { data = [], isLoading } = useQuery({
    queryKey: ['cost-calc-rates'],
    queryFn: () => costCalculatorApi.listRates(),
  });

  const [drawerOpen, setDrawerOpen] = useState(false);
  const [editing, setEditing] = useState<CostCalcRate | null>(null);
  const [form] = Form.useForm();
  const [seeding, setSeeding] = useState(false);

  const openNew = () => { setEditing(null); form.resetFields(); setDrawerOpen(true); };
  const openEdit = (r: CostCalcRate) => { setEditing(r); form.setFieldsValue(r); setDrawerOpen(true); };

  const seedDefaults = async () => {
    setSeeding(true);
    try {
      for (const r of SEED_RATES) {
        try { await costCalculatorApi.createRate(r); } catch { /* skip duplicates */ }
      }
      message.success('Default rates loaded');
      qc.invalidateQueries({ queryKey: ['cost-calc-rates'] });
    } finally { setSeeding(false); }
  };

  const saveMut = useMutation({
    mutationFn: (vals: any) => editing
      ? costCalculatorApi.updateRate(editing.id, vals)
      : costCalculatorApi.createRate(vals),
    onSuccess: () => {
      message.success('Saved');
      qc.invalidateQueries({ queryKey: ['cost-calc-rates'] });
      setDrawerOpen(false);
    },
    onError: (e: any) => message.error(e?.response?.data?.detail || 'Failed to save'),
  });

  const delMut = useMutation({
    mutationFn: (id: number) => costCalculatorApi.removeRate(id),
    onSuccess: () => { message.success('Deleted'); qc.invalidateQueries({ queryKey: ['cost-calc-rates'] }); },
  });

  return (
    <>
      <Card
        size="small"
        title="Reference Rate Tables"
        extra={
          <Space wrap>
            {data.length === 0 && !isLoading && (
              <Button onClick={seedDefaults} loading={seeding}>Load Defaults</Button>
            )}
            <Button type="primary" icon={<PlusOutlined />} onClick={openNew}>Add Rate</Button>
          </Space>
        }
      >
        {data.length === 0 && !isLoading ? (
          <Empty description={
            <span>No rates yet. Click <b>Load Defaults</b> to populate from the spreadsheet.</span>
          } />
        ) : (
          <Table
            rowKey="id"
            loading={isLoading}
            dataSource={data}
            size={isMobile ? 'small' : 'middle'}
            columns={[
              { title: 'Category', dataIndex: 'category', render: (v) => <Tag>{CATEGORIES[v] || v}</Tag>, width: 170 },
              { title: 'Name', dataIndex: 'name' },
              { title: 'L', dataIndex: 'length', width: 60, align: 'right', responsive: ['md'] },
              { title: 'W', dataIndex: 'width', width: 60, align: 'right', responsive: ['md'] },
              { title: 'Qty', dataIndex: 'qty', width: 80, align: 'right', responsive: ['md'] },
              { title: 'Unit', dataIndex: 'unit', width: 90, responsive: ['md'] },
              { title: 'Rate', dataIndex: 'rate', align: 'right', render: (v) => fmt(v, 4), width: 110 },
              {
                title: '', key: 'a', width: 100, render: (_, r) => (
                  <Space>
                    <Button size="small" icon={<EditOutlined />} onClick={() => openEdit(r)} />
                    <Popconfirm title="Delete this rate?" onConfirm={() => delMut.mutate(r.id)}>
                      <Button danger size="small" icon={<DeleteOutlined />} />
                    </Popconfirm>
                  </Space>
                ),
              },
            ]}
            pagination={{ pageSize: 50 }}
            scroll={{ x: 600 }}
          />
        )}
      </Card>

      <Drawer
        title={editing ? `Edit Rate #${editing.id}` : 'Add Rate'}
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        width={isMobile ? '100%' : 420}
        destroyOnClose
      >
        <Form form={form} layout="vertical" onFinish={(v) => saveMut.mutate(v)} onFinishFailed={notifyMissingFields()}>
          <Form.Item name="category" label="Category" rules={[{ required: true }]}>
            <Input placeholder="e.g. uv, drip_off, gold_foiling…" />
          </Form.Item>
          <Form.Item name="name" label="Name" rules={[{ required: true }]}>
            <Input />
          </Form.Item>
          <Row gutter={8}>
            <Col span={12}><Form.Item name="length" label="Length"><InputNumber style={{ width: '100%' }} /></Form.Item></Col>
            <Col span={12}><Form.Item name="width" label="Width"><InputNumber style={{ width: '100%' }} /></Form.Item></Col>
            <Col span={12}><Form.Item name="qty" label="Qty"><InputNumber style={{ width: '100%' }} /></Form.Item></Col>
            <Col span={12}><Form.Item name="unit" label="Unit"><Input /></Form.Item></Col>
          </Row>
          <Form.Item name="rate" label="Rate" rules={[{ required: true }]}>
            <InputNumber style={{ width: '100%' }} step={0.01} precision={4} />
          </Form.Item>
          <Form.Item name="notes" label="Notes">
            <Input.TextArea rows={2} />
          </Form.Item>
          <Button type="primary" htmlType="submit" loading={saveMut.isPending} icon={<SaveOutlined />} block>
            Save
          </Button>
        </Form>
      </Drawer>
    </>
  );
}

// ── Main ───────────────────────────────────────────────
export default function CostCalculator() {
  const screens = useBreakpoint();
  const isMobile = !screens.md;
  const [activeTab, setActiveTab] = useState('calc');
  const [editingId, setEditingId] = useState<number | null>(null);
  const [initial, setInitial] = useState<CostCalcInputs>(DEFAULTS);

  const onEdit = (rec: CostCalculation) => {
    const { id: _id, results: _r, created_at: _c, updated_at: _u, created_by: _cb, ...rest } = rec;
    setInitial({ ...DEFAULTS, ...rest, notes: rest.notes ?? '' });
    setEditingId(rec.id);
    setActiveTab('calc');
  };

  const onClear = () => { setEditingId(null); setInitial(DEFAULTS); };

  return (
    <div>
      <Space style={{ marginBottom: 16 }} align="center">
        <CalculatorOutlined style={{ fontSize: 22 }} />
        <Title level={isMobile ? 4 : 3} style={{ margin: 0 }}>Cost Calculator</Title>
      </Space>
      <Tabs
        activeKey={activeTab}
        onChange={setActiveTab}
        size={isMobile ? 'small' : 'middle'}
        items={[
          {
            key: 'calc',
            label: editingId ? `Calculator (#${editingId})` : 'Calculator',
            children: (
              <CalculatorTab
                initial={initial}
                editingId={editingId}
                onSaved={(rec) => { setEditingId(rec.id); setInitial({ ...DEFAULTS, ...rec, notes: rec.notes ?? '' } as any); }}
                onClear={onClear}
              />
            ),
          },
          { key: 'history', label: 'History', children: <HistoryTab onEdit={onEdit} /> },
          { key: 'rates', label: 'Reference Rates', children: <RatesTab /> },
        ]}
      />
    </div>
  );
}
